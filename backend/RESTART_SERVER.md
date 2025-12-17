# IMPORTANT: Restart Backend Server

The translation module has been updated to use `deep-translator` instead of `googletrans`.

## Steps to Restart:

1. **Stop the current backend server:**
   - Find the terminal/command prompt where `python app.py` is running
   - Press `Ctrl+C` to stop it

2. **Restart the server:**
   ```bash
   cd backend
   python app.py
   ```

3. **Verify translation is working:**
   - The server should start without errors
   - Try uploading an image and selecting Telugu or another language
   - The plant information should now be translated

## What Changed:

- Replaced `googletrans` with `deep-translator` (more reliable)
- Added language code mapping for all supported languages
- Translation should now work for: Telugu, Hindi, Tamil, Kannada, Malayalam, Bengali, Gujarati, Marathi, Urdu, and more

## If you see errors:

- Make sure `deep-translator==1.11.4` is installed: `pip install deep-translator==1.11.4`
- Check that the backend server is running on port 5000
- Check browser console for any network errors

