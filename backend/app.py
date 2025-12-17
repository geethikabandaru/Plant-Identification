from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import os
import json
import uuid
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Optional deps (handled gracefully)
try:
    from identify import predict_plant
    HAS_IDENTIFY = True
except Exception:
    HAS_IDENTIFY = False
    def predict_plant(_path):
        raise NotImplementedError("identify.predict_plant is not available")

try:
    from translate import translate_plant_info
    HAS_TRANSLATE = True
except Exception:
    HAS_TRANSLATE = False
    def translate_plant_info(x, _lang):
        return x  # fall back to original content

try:
    from tts import generate_tts
    # Test that TTS actually works
    try:
        test_result = generate_tts("test", "en")
        if test_result and len(test_result) > 100:
            HAS_TTS = True
            print("[Server] TTS module loaded and tested successfully")
        else:
            HAS_TTS = False
            print("[Server] TTS module loaded but test returned empty/invalid result")
    except Exception as test_error:
        HAS_TTS = False
        print(f"[Server] TTS module test failed: {test_error}")
except Exception as e:
    HAS_TTS = False
    print(f"[Server] TTS module not available: {e}")
    def generate_tts(*_args, **_kwargs):
        return ""  # no audio available

# --- Environment ---
load_dotenv()

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}}, supports_credentials=True)

# --- Paths & folders ---
UPLOAD_FOLDER = "uploads"
AUDIO_FOLDER = "static/audio"
USERS_FILE = "users.json"
DATA_FOLDER = "data"
PLANT_INFO_FILE = os.path.join(DATA_FOLDER, "plant_data.json")
HISTORY_FOLDER = os.path.join(DATA_FOLDER, "history")
FEEDBACK_FOLDER = os.path.join(DATA_FOLDER, "feedback")

for p in [UPLOAD_FOLDER, AUDIO_FOLDER, DATA_FOLDER, HISTORY_FOLDER, FEEDBACK_FOLDER]:
    os.makedirs(p, exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

# In-memory store for password reset tokens
password_reset_tokens = {}


# ---------------- helpers ----------------
def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def secure_save_file(file_obj, filename_no_ext: str):
    """
    Saves file using secure_filename and given id for name.
    Returns final filename or None.
    """
    if not file_obj or file_obj.filename == "":
        return None
    if not allowed_file(file_obj.filename):
        return None
    original = secure_filename(file_obj.filename)
    ext = original.rsplit(".", 1)[1].lower()
    final_name = f"{filename_no_ext}.{ext}"
    dest = os.path.join(UPLOAD_FOLDER, final_name)
    file_obj.save(dest)
    return final_name

def get_plant_info(label: str):
    try:
        if not os.path.exists(PLANT_INFO_FILE):
            return None
        with open(PLANT_INFO_FILE, "r", encoding="utf-8") as f:
            info_data = json.load(f)
        return info_data.get(label)
    except Exception as e:
        print(f"[Plant Info Error] {label}: {e}")
        return None

def read_users_file():
    if not os.path.exists(USERS_FILE):
        return []
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def write_users_file(users):
    try:
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(users, f, indent=2)
    except Exception as e:
        print(f"[Write Users Error] {e}")

def authenticate_user(email, password) -> bool:
    """
    Legacy file-based authentication.
    """
    users = read_users_file()
    return any(u.get("email") == email and u.get("password") == password for u in users)

def send_reset_email(email: str, token: str) -> bool:
    """
    Dev-friendly password reset (prints to console).
    Replace with SMTP later if needed.
    """
    try:
        reset_url = f"http://localhost:3000/reset-password?token={token}"
        print(f"[DEV MODE] Password reset link for {email}: {reset_url}")
        return True
    except Exception as e:
        print(f"Email sending error: {e}")
        return False


# ---------------- Routes ----------------

@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint to verify server is running"""
    model_loaded = False
    try:
        if HAS_IDENTIFY:
            from identify import _model
            model_loaded = _model is not None
    except:
        pass
    
    return jsonify({
        "status": "ok",
        "has_translate": HAS_TRANSLATE,
        "has_tts": HAS_TTS,
        "has_identify": HAS_IDENTIFY,
        "model_loaded": model_loaded
    }), 200

@app.route("/uploads/<path:filename>")
def serve_image(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

# --- Signup ---
@app.route("/signup", methods=["POST"])
def signup():
    try:
        data = request.get_json(force=True)
        username = data.get("username")
        email = data.get("email")
        password = data.get("password")

        if not username or not email or not password:
            return jsonify({"message": "All fields are required"}), 400

        users = read_users_file()
        if any(u.get("email") == email for u in users):
            return jsonify({"message": "Email already exists"}), 409

        users.append({
            "username": username,
            "email": email,
            "password": password,
            "isAdmin": False
        })
        write_users_file(users)
        return jsonify({"message": "User registered successfully"}), 201
    except Exception as e:
        print(f"[Signup Error] {e}")
        return jsonify({"message": "Internal server error"}), 500

# --- Login ---
@app.route("/login", methods=["POST"])
def login():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        if not email or not password:
            return jsonify({"error": "Email and password required"}), 400

        users = read_users_file()
        user = next((u for u in users if u.get("email") == email and u.get("password") == password), None)
        if not user:
            return jsonify({"error": "Invalid email or password"}), 401

        user_response = {
            "username": user.get("username"),
            "email": user.get("email"),
            "isAdmin": user.get("isAdmin", False)
        }
        return jsonify({"message": "Login successful", "user": user_response}), 200
    except Exception as e:
        print(f"[Login Error] {e}")
        return jsonify({"error": "Failed to process login"}), 500

# --- Identify plant ---
@app.route("/identify", methods=["POST"])
def identify_plant_route():
    try:
        if "image" not in request.files:
            return jsonify({"error": "No image uploaded"}), 400

        if not HAS_IDENTIFY:
            return jsonify({"error": "Plant identification not available on server"}), 501

        image = request.files["image"]
        language = request.form.get("language", "en")
        entry_id = str(uuid.uuid4())

        filename = secure_save_file(image, entry_id)
        if not filename:
            return jsonify({"error": "Invalid image format"}), 400

        image_path = os.path.join(UPLOAD_FOLDER, filename)
        try:
            label, confidence = predict_plant(image_path)
        except Exception as e:
            print(f"[predict_plant error] {e}")
            label, confidence = "Unknown", 0.0

        english_info = get_plant_info(label)
        if not english_info:
            return jsonify({"error": f"No info found for '{label}'"}), 404

        try:
            if HAS_TRANSLATE and language != 'en':
                translated_info = translate_plant_info(english_info, language)
                # Ensure we got a valid dict back
                if not isinstance(translated_info, dict):
                    print(f"[Warning] Translation returned non-dict: {type(translated_info)}, using English")
                    translated_info = english_info
            else:
                translated_info = english_info
        except Exception as e:
            import traceback
            print(f"[translate error] {e}")
            print(f"[translate traceback]\n{traceback.format_exc()}")
            translated_info = english_info

        try:
            if HAS_TTS and language:
                print(f"[Identify] Generating TTS for language: {language}")
                audio_base64 = generate_tts(translated_info, language, is_full_info=True)
                if audio_base64:
                    print(f"[Identify] TTS generated successfully (length: {len(audio_base64)})")
                else:
                    print("[Identify] TTS generation returned empty string")
            else:
                audio_base64 = ""
                if not HAS_TTS:
                    print("[Identify] TTS not available (HAS_TTS=False)")
        except Exception as e:
            import traceback
            print(f"[tts error] {e}")
            print(f"[tts traceback]\n{traceback.format_exc()}")
            audio_base64 = ""

        image_url = f"/uploads/{filename}"

        # Ensure translated_info is a valid dict and JSON-serializable
        if not isinstance(translated_info, dict):
            print(f"[Warning] translated_info is not a dict: {type(translated_info)}")
            translated_info = english_info
        
        # Ensure all values are JSON-serializable
        try:
            import json
            json.dumps(translated_info)  # Test serialization
        except (TypeError, ValueError) as e:
            print(f"[Warning] translated_info not JSON-serializable: {e}")
            translated_info = english_info

        return jsonify({
            "id": entry_id,
            "plantName": label,
            "confidence": confidence,
            "info": translated_info,
            "tts": audio_base64,
            "imageUrl": image_url
        }), 200
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"[Identify Error] {e}")
        print(f"[Identify Error Traceback]\n{error_details}")
        return jsonify({
            "error": "Failed to identify plant",
            "details": str(e) if app.debug else "Internal server error"
        }), 500

# --- Translate ---
@app.route("/translate", methods=["POST"])
def translate_route():
    try:
        data = request.get_json(force=True)
        content = data.get("content")
        language = data.get("language", "en")
        if not content or not isinstance(content, dict):
            return jsonify({"error": "Missing or invalid content"}), 400
        if not HAS_TRANSLATE:
            return jsonify(content), 200
        try:
            translated = translate_plant_info(content, language)
        except Exception as e:
            print(f"[translate_plant_info error] {e}")
            translated = content
        return jsonify(translated), 200
    except Exception as e:
        print(f"[Translate Error] {e}")
        return jsonify({"error": "Translation failed"}), 500

# --- Get original plant info ---
@app.route("/get_original_plant_info", methods=["POST"])
def get_original_plant_info():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        plant_name = data.get("plant_name")
        if not email or not password:
            return jsonify({"error": "Authentication required"}), 401
        if not authenticate_user(email, password):
            return jsonify({"error": "Invalid credentials"}), 401
        if not plant_name:
            return jsonify({"error": "Plant name is required"}), 400
        original_info = get_plant_info(plant_name)
        if not original_info:
            return jsonify({"error": f"No data found for plant: {plant_name}"}), 404
        return jsonify(original_info), 200
    except Exception as e:
        print(f"[Get Original Plant Info Error] {e}")
        return jsonify({"error": "Failed to get original plant info"}), 500

# --- TTS route ---
@app.route("/tts", methods=["POST"])
def tts_route():
    try:
        if not HAS_TTS:
            import traceback
            print(f"[TTS Error] TTS module not available. HAS_TTS={HAS_TTS}")
            print(f"[TTS Traceback]\n{traceback.format_exc()}")
            return jsonify({"error": "TTS not available on server. Please ensure gTTS is installed."}), 501

        data = request.get_json(force=True)
        text = data.get("text", "")
        language = data.get("language", "en")
        info = data.get("info")
        
        audio_base64 = ""
        if info and isinstance(info, dict):
            try:
                print(f"[TTS] Generating audio for info dict, language: {language}")
                audio_base64 = generate_tts(info, language, is_full_info=True)
                if not audio_base64:
                    print("[TTS] generate_tts returned empty string")
            except Exception as e:
                import traceback
                print(f"[generate_tts error] {e}")
                print(f"[generate_tts traceback]\n{traceback.format_exc()}")
                audio_base64 = ""
        elif text:
            try:
                print(f"[TTS] Generating audio for text, language: {language}")
                audio_base64 = generate_tts(text, language)
                if not audio_base64:
                    print("[TTS] generate_tts returned empty string")
            except Exception as e:
                import traceback
                print(f"[generate_tts error] {e}")
                print(f"[generate_tts traceback]\n{traceback.format_exc()}")
                audio_base64 = ""
        else:
            return jsonify({"error": "No input provided for TTS"}), 400
        
        if not audio_base64 or len(audio_base64) < 100:
            error_msg = "TTS generation failed or returned invalid data. Check server logs for details."
            print(f"[TTS Error] {error_msg} (base64 length: {len(audio_base64) if audio_base64 else 0})")
            return jsonify({"error": error_msg}), 500
        
        print(f"[TTS] Successfully generated audio (base64 length: {len(audio_base64)} chars)")
        return jsonify({"audioBase64": audio_base64}), 200
    except Exception as e:
        import traceback
        print(f"[TTS Error] {e}")
        print(f"[TTS Traceback]\n{traceback.format_exc()}")
        return jsonify({"error": "TTS failed", "details": str(e) if app.debug else "Internal server error"}), 500

# --- Save history ---
@app.route("/save_history", methods=["POST"])
def save_history():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        plant_data = data.get("plant_data")
        if not email or not password or not isinstance(plant_data, dict):
            return jsonify({"error": "Missing or invalid fields"}), 400
        if not authenticate_user(email, password):
            return jsonify({"error": "Authentication failed"}), 401
        file_path = os.path.join(HISTORY_FOLDER, f"{email}.json")
        history = []
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    history = json.load(f)
            except Exception:
                history = []
        existing_id = plant_data.get("id")
        found_by_id = False
        plant_name = plant_data.get("plantName")
        updated_history = []
        for entry in history:
            if existing_id and entry.get("id") == existing_id:
                found_by_id = True
                continue
            if plant_name and entry.get("plantName") == plant_name:
                continue
            updated_history.append(entry)
        if not found_by_id and not existing_id:
            plant_data["id"] = str(uuid.uuid4())
        plant_data.setdefault("timestamp", datetime.now().isoformat())
        updated_history.insert(0, plant_data)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(updated_history, f, indent=2)
        return jsonify({"status": "saved", "history": updated_history}), 200
    except Exception as e:
        print(f"[Save History Error] {e}")
        return jsonify({"error": "Failed to save history"}), 500

# --- Get history ---
@app.route("/get_history", methods=["POST"])
def get_history():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        if not authenticate_user(email, password):
            return jsonify({"error": "Authentication failed"}), 401
        file_path = os.path.join(HISTORY_FOLDER, f"{email}.json")
        if not os.path.exists(file_path):
            return jsonify([]), 200
        with open(file_path, "r", encoding="utf-8") as f:
            history = json.load(f)
        default_time = "1970-01-01T00:00:00Z"
        history.sort(key=lambda x: x.get("timestamp", default_time), reverse=True)
        return jsonify(history), 200
    except Exception as e:
        print(f"[Get History Error] {e}")
        return jsonify({"error": "Failed to load history"}), 500

# --- Clear history ---
@app.route("/clear_history", methods=["POST"])
def clear_history():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        if not authenticate_user(email, password):
            return jsonify({"error": "Authentication failed"}), 401
        file_path = os.path.join(HISTORY_FOLDER, f"{email}.json")
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception as e:
                print(f"[Clear History Remove Error] {e}")
        return jsonify({"status": "cleared"}), 200
    except Exception as e:
        print(f"[Clear History Error] {e}")
        return jsonify({"error": "Failed to clear history"}), 500

# --- Delete history entry ---
@app.route("/delete_entry", methods=["POST"])
def delete_entry():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        entry_id = data.get("entry_id")
        if not email or not password or not entry_id:
            return jsonify({"error": "Missing required fields"}), 400
        if not authenticate_user(email, password):
            return jsonify({"error": "Authentication failed"}), 401
        file_path = os.path.join(HISTORY_FOLDER, f"{email}.json")
        if not os.path.exists(file_path):
            return jsonify({"error": "History not found"}), 404
        with open(file_path, "r", encoding="utf-8") as f:
            history = json.load(f)
        updated_history = [entry for entry in history if entry.get("id") != entry_id]
        for ext in ALLOWED_EXTENSIONS:
            image_path = os.path.join(UPLOAD_FOLDER, f"{entry_id}.{ext}")
            if os.path.exists(image_path):
                try:
                    os.remove(image_path)
                except Exception as e:
                    print(f"[Delete Entry Image Error] {e}")
                break
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(updated_history, f, indent=2)
        return jsonify({"status": "deleted", "history": updated_history}), 200
    except Exception as e:
        print(f"[Delete Entry Error] {e}")
        return jsonify({"error": "Failed to delete entry"}), 500

# --- Request password reset ---
@app.route("/request_reset", methods=["POST"])
def request_reset():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        if not email:
            return jsonify({"error": "Email is required"}), 400
        users = read_users_file()
        user_exists = any(u.get("email") == email for u in users)
        # generic response to avoid enumeration
        if not user_exists:
            return jsonify({"message": "If your email exists in our system, you will receive a password reset link"}), 200
        token = uuid.uuid4().hex + uuid.uuid4().hex
        expiration = datetime.now() + timedelta(hours=1)
        password_reset_tokens[token] = {"email": email, "expiration": expiration}
        email_sent = send_reset_email(email, token)
        if email_sent:
            return jsonify({"message": "Password reset link sent successfully"}), 200
        else:
            return jsonify({"error": "Failed to send reset email"}), 500
    except Exception as e:
        print(f"[Request Reset Error] {e}")
        return jsonify({"error": "An error occurred during the password reset request"}), 500

# --- Validate token ---
@app.route("/validate_token", methods=["POST"])
def validate_token():
    try:
        data = request.get_json(force=True)
        token = data.get("token")
        if not token:
            return jsonify({"error": "Token is required"}), 400
        token_data = password_reset_tokens.get(token)
        if not token_data:
            return jsonify({"error": "Invalid or expired token"}), 400
        if datetime.now() > token_data.get("expiration"):
            password_reset_tokens.pop(token, None)
            return jsonify({"error": "Token has expired"}), 400
        return jsonify({"valid": True}), 200
    except Exception as e:
        print(f"[Validate Token Error] {e}")
        return jsonify({"error": "An error occurred during token validation"}), 500

# --- Reset password ---
@app.route("/reset_password", methods=["POST"])
def reset_password():
    try:
        data = request.get_json(force=True)
        token = data.get("token")
        new_password = data.get("new_password")
        if not token or not new_password:
            return jsonify({"error": "Token and new password are required"}), 400
        token_data = password_reset_tokens.get(token)
        if not token_data:
            return jsonify({"error": "Invalid or expired token"}), 400
        if datetime.now() > token_data.get("expiration"):
            password_reset_tokens.pop(token, None)
            return jsonify({"error": "Token has expired"}), 400
        email = token_data.get("email")
        users = read_users_file()
        changed = False
        for u in users:
            if u.get("email") == email:
                u["password"] = new_password
                changed = True
                break
        if changed:
            write_users_file(users)
        password_reset_tokens.pop(token, None)
        return jsonify({"message": "Password reset successful"}), 200
    except Exception as e:
        print(f"[Reset Password Error] {e}")
        return jsonify({"error": "An error occurred during password reset"}), 500

# --- Delete account ---
@app.route("/delete_account", methods=["POST"])
def delete_account():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        confirmation = data.get("confirmation")
        if not email or not password:
            return jsonify({"message": "Email and password are required"}), 400
        if confirmation != "DELETE":
            return jsonify({"message": "Invalid confirmation code"}), 400
        users = read_users_file()
        user_index = next((i for i, u in enumerate(users) if u.get("email") == email), None)
        if user_index is None:
            return jsonify({"message": "User not found"}), 404
        if users[user_index].get("password") != password:
            return jsonify({"message": "Incorrect password"}), 401
        # delete images from history
        history_file = os.path.join(HISTORY_FOLDER, f"{email}.json")
        history_entries = []
        if os.path.exists(history_file):
            try:
                with open(history_file, "r", encoding="utf-8") as f:
                    history_entries = json.load(f)
            except Exception as e:
                print(f"[Read History Error] {e}")
        for entry in history_entries:
            entry_id = entry.get("id")
            if not entry_id:
                continue
            for ext in ALLOWED_EXTENSIONS:
                image_path = os.path.join(UPLOAD_FOLDER, f"{entry_id}.{ext}")
                if os.path.exists(image_path):
                    try:
                        os.remove(image_path)
                    except Exception as e:
                        print(f"[Delete Image Error] {e}")
        # delete history file
        if os.path.exists(history_file):
            try:
                os.remove(history_file)
            except Exception as e:
                print(f"[Remove History File Error] {e}")
        # delete feedback entries linked to email
        try:
            for fname in os.listdir(FEEDBACK_FOLDER):
                fpath = os.path.join(FEEDBACK_FOLDER, fname)
                if os.path.isfile(fpath) and fname.endswith(".json"):
                    try:
                        with open(fpath, "r", encoding="utf-8") as f:
                        # if the file is corrupted, skip it safely
                            fb = json.load(f)
                        if fb.get("email") == email:
                            os.remove(fpath)
                    except Exception:
                        pass
        except Exception as e:
            print(f"[Feedback cleanup error] {e}")
        # remove user and save
        users.pop(user_index)
        write_users_file(users)
        return jsonify({"message": "Account successfully deleted"}), 200
    except Exception as e:
        print(f"[Delete Account Error] {e}")
        return jsonify({"message": "An error occurred during account deletion"}), 500

# --- Submit feedback ---
@app.route("/submit_feedback", methods=["POST"])
def submit_feedback():
    try:
        feedback_id = str(uuid.uuid4())
        timestamp = datetime.now().isoformat()
        screenshot_filename = None

        if request.content_type and request.content_type.startswith("multipart/form-data"):
            name = request.form.get("name", "Anonymous")
            email = request.form.get("email", "")
            feedback_type = request.form.get("feedbackType", "general")
            feedback_text = request.form.get("feedbackText", "")
            rating = request.form.get("rating", "0")
            if "screenshot" in request.files:
                screenshot = request.files["screenshot"]
                if screenshot and allowed_file(screenshot.filename):
                    screenshot_filename = secure_save_file(screenshot, f"feedback_{feedback_id}")
        else:
            data = request.get_json(force=True)
            name = data.get("name", "Anonymous")
            email = data.get("email", "")
            feedback_type = data.get("feedbackType", "general")
            feedback_text = data.get("feedbackText", "")
            rating = data.get("rating", 0)

        try:
            rating = int(rating)
        except Exception:
            rating = 0

        if not feedback_text:
            return jsonify({"error": "Feedback text is required"}), 400

        feedback_entry = {
            "id": feedback_id,
            "name": name,
            "email": email,
            "type": feedback_type,
            "text": feedback_text,
            "rating": rating,
            "timestamp": timestamp,
            "status": "new"
        }
        if screenshot_filename:
            feedback_entry["screenshot"] = screenshot_filename
            feedback_entry["screenshot_url"] = f"/uploads/{screenshot_filename}"

        feedback_file = os.path.join(FEEDBACK_FOLDER, f"{feedback_id}.json")
        try:
            with open(feedback_file, "w", encoding="utf-8") as f:
                json.dump(feedback_entry, f, indent=2)
        except Exception as e:
            print(f"[Write Feedback Error] {e}")

        return jsonify({"message": "Feedback submitted successfully", "id": feedback_id}), 201
    except Exception as e:
        print(f"[Submit Feedback Error] {e}")
        return jsonify({"error": "An error occurred while submitting feedback"}), 500

# --- Update profile ---
@app.route("/update_profile", methods=["POST"])
def update_profile():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        username = data.get("username")
        if not email or not password:
            return jsonify({"message": "Email and password are required"}), 400
        users = read_users_file()
        user = next((u for u in users if u.get("email") == email), None)
        if not user:
            return jsonify({"message": "User not found"}), 404
        if user.get("password") != password:
            return jsonify({"message": "Authentication failed"}), 401
        user["username"] = username
        write_users_file(users)
        return jsonify({"message": "Profile updated successfully"}), 200
    except Exception as e:
        print(f"[Update Profile Error] {e}")
        return jsonify({"message": "An error occurred while updating profile"}), 500

# --- Change password ---
@app.route("/change_password", methods=["POST"])
def change_password():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        current_password = data.get("current_password")
        new_password = data.get("new_password")
        if not email or not current_password or not new_password:
            return jsonify({"message": "Email, current password, and new password are required"}), 400
        users = read_users_file()
        user = next((u for u in users if u.get("email") == email), None)
        if not user:
            return jsonify({"message": "User not found"}), 404
        if user.get("password") != current_password:
            return jsonify({"message": "Current password is incorrect"}), 401
        user["password"] = new_password
        write_users_file(users)
        return jsonify({"message": "Password changed successfully"}), 200
    except Exception as e:
        print(f"[Change Password Error] {e}")
        return jsonify({"message": "An error occurred while changing password"}), 500

# --- Update settings ---
@app.route("/update_settings", methods=["POST"])
def update_settings():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        settings = data.get("settings", {})
        if not email or not password:
            return jsonify({"message": "Email and password are required"}), 400
        users = read_users_file()
        user = next((u for u in users if u.get("email") == email), None)
        if not user:
            return jsonify({"message": "User not found"}), 404
        if user.get("password") != password:
            return jsonify({"message": "Authentication failed"}), 401
        user["settings"] = settings
        write_users_file(users)
        return jsonify({"message": "Settings updated successfully"}), 200
    except Exception as e:
        print(f"[Update Settings Error] {e}")
        return jsonify({"message": "An error occurred while updating settings"}), 500

# --- Admin: Get all users ---
@app.route("/admin/users", methods=["POST"])
def admin_get_all_users():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")
        if not email or not password:
            return jsonify({"error": "Authentication required"}), 401
        users = read_users_file()
        admin_user = next((u for u in users if u.get("email") == email and u.get("password") == password and u.get("isAdmin", False) is True), None)
        if not admin_user:
            return jsonify({"error": "Unauthorized access"}), 403
        user_list = [{"username": u.get("username"), "email": u.get("email"), "isAdmin": u.get("isAdmin", False)} for u in users]
        return jsonify({"users": user_list}), 200
    except Exception as e:
        print(f"[Admin/Get Users Error] {e}")
        return jsonify({"error": "Failed to fetch users"}), 500

# --- Admin: Update user admin status ---
@app.route("/admin/update-user", methods=["POST"])
def admin_update_user():
    try:
        data = request.get_json(force=True)
        admin_email = data.get("adminEmail")
        admin_password = data.get("adminPassword")
        target_email = data.get("targetEmail")
        is_admin = data.get("isAdmin", False)
        if not admin_email or not admin_password or not target_email:
            return jsonify({"error": "Required fields missing"}), 400
        users = read_users_file()
        admin_user = next((u for u in users if u.get("email") == admin_email and u.get("password") == admin_password and u.get("isAdmin", False) is True), None)
        if not admin_user:
            return jsonify({"error": "Unauthorized access"}), 403
        target_user = next((u for u in users if u.get("email") == target_email), None)
        if not target_user:
            return jsonify({"error": "User not found"}), 404
        target_user["isAdmin"] = bool(is_admin)
        write_users_file(users)
        return jsonify({"message": "User updated successfully"}), 200
    except Exception as e:
        print(f"[Admin/Update User Error] {e}")
        return jsonify({"error": "Failed to update user"}), 500

# --- Pre-load model on server start (optional, but helps with first request) ---
def preload_model():
    """Pre-load the model in background to avoid first-request delay"""
    try:
        if HAS_IDENTIFY:
            print("[Server] Pre-loading ML model...")
            from identify import predict_plant
            # Try to trigger model loading by predicting a dummy image
            # This will load the model in the background
            import threading
            def load_model():
                try:
                    # Create a dummy image file path (won't actually predict, just trigger loading)
                    # The model will be loaded when first predict_plant is called
                    print("[Server] Model will be loaded on first prediction request")
                except Exception as e:
                    print(f"[Server] Model pre-load warning: {e}")
            threading.Thread(target=load_model, daemon=True).start()
    except Exception as e:
        print(f"[Server] Could not pre-load model: {e}")

# --- Run server ---
if __name__ == "__main__":
    # Ensure UTF-8 JSON responses
    app.config["JSON_AS_ASCII"] = False
    # Pre-load model in background
    preload_model()
    print("[Server] Starting Flask server on http://localhost:5000")
    print("[Server] Model will be loaded on first identification request")
    app.run(debug=True, threaded=True)
