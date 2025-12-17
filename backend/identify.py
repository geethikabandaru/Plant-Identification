# identify.py
import os
import threading
import numpy as np
import tensorflow as tf
from tensorflow.keras.preprocessing import image
from download_model import download_model

# ----- Constants -----
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "model", "medicinal_plants_xception.h5")

# Labels must match the model output order exactly
CLASS_LABELS = [
    "Aloevera", "Amla", "Amruta_Balli", "Arali", "Ashoka", "Astma_weed", "Badipala", "Balloon_Vine", "Bamboo", "Beans",
    "Betel", "Brahmi", "Bringaraja", "camphor", "Caricature", "Castor", "Catharanthus", "Chakte", "Chilly",
    "Citron lime (herelikai)", "Coffee", "Common rue(naagdalli)", "Coriender", "Curry_Leaf", "Doddapatre",
    "Drumstick", "Ekka", "Eucalyptus", "Ganigale", "Ganike", "Gasagase", "Ginger", "Globe Amarnath", "Guava", "Henna",
    "Hibiscus", "Honge", "Insulin", "Jackfruit", "Jasmine", "kamakasturi", "Kambajala", "Kasambruga", "kepala",
    "Kohlrabi", "Lantana", "Lemon", "Lemon_grass", "Malabar_Nut", "Malabar_Spinach", "Mango", "Marigold", "Mint",
    "Neem", "Nelavembu", "Nerale", "Nooni", "Onion", "Padri", "Palak(Spinach)", "Pappaya", "Parijatha", "Pea",
    "Pepper", "Pomegranate", "Pumpkin", "Raddish", "Rose", "Sampige", "Sapota", "Seethaashoka", "Seethapala",
    "Spinach1", "Tamarind", "Taro", "Tecoma", "Thumbe", "Tomato", "Tulasi", "Turmeric"
]

# ----- Lazy-loaded model -----
_model = None
_model_lock = threading.Lock()


def _enable_safe_gpu_growth():
    """Avoid TF grabbing all GPU memory (no-op on CPU-only systems)."""
    try:
        gpus = tf.config.list_physical_devices("GPU")
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)
    except Exception:
        pass


def _load_model_if_needed():
    global _model
    if _model is not None:
        return

    with _model_lock:
        if _model is not None:
            return

        # Ensure model file exists (download if needed)
        print("[Model] Checking for model file...")
        download_model()
        if not os.path.isfile(MODEL_PATH):
            raise FileNotFoundError(f"Model file not found at: {MODEL_PATH}")

        print("[Model] Loading TensorFlow model (this may take 30-60 seconds on first load)...")
        _enable_safe_gpu_growth()

        # Keras 3 can be strict with legacy .h5 files. safe_mode=False allows legacy layers.
        # compile=False avoids looking for missing training config/optimizer.
        _model = tf.keras.models.load_model(
            MODEL_PATH,
            compile=False,
            safe_mode=False  # important for many legacy H5 models
        )
        print("[Model] Model loaded successfully, warming up...")
        # Optional: build once to avoid first-call latency surprises
        try:
            _model.predict(np.zeros((1, 224, 224, 3), dtype=np.float32), verbose=0)
            print("[Model] Model warmed up and ready!")
        except Exception:
            # If the input size differs, the next real call will still work; ignore warmup errors.
            print("[Model] Model loaded (warmup skipped)")
            pass


def _preprocess(img_path: str) -> np.ndarray:
    """Load and normalize image to shape (1, 224, 224, 3) in [0,1]."""
    img = image.load_img(img_path, target_size=(224, 224))
    arr = image.img_to_array(img).astype("float32") / 255.0
    return np.expand_dims(arr, axis=0)


def predict_plant(image_path: str):
    """
    Returns (label: str, confidence: float)
    On any failure, returns ("Unknown", 0.0) instead of raising.
    """
    try:
        print("[Predict] Loading model if needed...")
        _load_model_if_needed()
        print("[Predict] Model loaded, preprocessing image...")
        batch = _preprocess(image_path)
        print("[Predict] Running prediction...")

        preds = _model.predict(batch)
        # Ensure we have a 2D array [batch, classes]
        if preds.ndim == 1:
            preds = np.expand_dims(preds, 0)

        idx = int(np.argmax(preds[0]))
        # Defensive checks in case label count doesn't match model logits
        if idx < 0 or idx >= len(CLASS_LABELS):
            return "Unknown", 0.0

        conf = float(preds[0][idx])
        print(f"[Predict] Prediction complete: {CLASS_LABELS[idx]} ({conf:.2%})")
        return CLASS_LABELS[idx], conf
    except Exception as e:
        import traceback
        print(f"[Prediction Error] {e}")
        print(f"[Prediction Traceback]\n{traceback.format_exc()}")
        return "Unknown", 0.0
