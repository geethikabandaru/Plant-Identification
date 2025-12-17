# TTS (Text-to-Speech) Fix Instructions

## Problem
Network error when trying to generate audio/voice for plant information.

## Solution Applied
1. ✅ Installed gTTS library
2. ✅ Fixed TTS endpoint error handling
3. ✅ Improved audio player to handle base64 audio
4. ✅ Added automatic TTS generation on plant identification
5. ✅ Increased timeout to 60 seconds

## IMPORTANT: Restart Backend Server

The backend server **MUST be restarted** for the TTS module to load properly.

### Steps:
1. **Stop the current server:**
   - Find the terminal/command prompt where `python app.py` is running
   - Press `Ctrl+C` to stop it

2. **Restart the server:**
   ```bash
   cd Leaf-Lens/backend
   python app.py
   ```

3. **Verify TTS is loaded:**
   - You should see in the console: `[Server] TTS module loaded and tested successfully`
   - If you see an error, check that gTTS is installed: `pip install gtts`

## How to Use

1. **Upload a plant image** and identify it
2. **Audio will be generated automatically** when the plant is identified
3. **Or click the "Speak" button** to manually generate audio
4. **The audio will play automatically** when ready

## Troubleshooting

### If you still get "Network Error":
- ✅ Check that the backend server is running: `netstat -ano | findstr :5000`
- ✅ Restart the backend server (this is critical!)
- ✅ Check backend console for error messages
- ✅ Verify gTTS is installed: `pip install gtts`

### If audio doesn't play:
- ✅ Check browser console for errors
- ✅ Verify the audio source is valid (should start with `data:audio/mp3;base64,`)
- ✅ Try clicking the "Speak" button again

## What Was Fixed

- **TTS Module**: Now properly loads and tests on server startup
- **Error Handling**: Better error messages for network issues
- **Audio Player**: Handles base64 audio sources correctly
- **Auto-Generation**: TTS is generated automatically when identifying plants
- **Timeout**: Increased to 60 seconds for longer text

