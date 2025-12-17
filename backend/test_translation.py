#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Quick test script to verify translation is working"""

import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from translate import translate_plant_info
    
    # Test data
    test_info = {
        "scientific_name": "Aloe vera",
        "family": "Asphodelaceae",
        "description": "Aloe vera is a medicinal plant with anti-inflammatory properties.",
        "medicinal_uses": ["Wound healing", "Skin care", "Digestive health"],
        "regions": ["India", "Africa", "Mediterranean"]
    }
    
    print("Testing translation to Telugu (te)...")
    telugu_result = translate_plant_info(test_info, "te")
    print("SUCCESS: Telugu translation successful!")
    print(f"  Number of keys: {len(telugu_result)}")
    print(f"  First key: {list(telugu_result.keys())[0] if telugu_result else 'None'}")
    
    print("\nTesting translation to Hindi (hi)...")
    hindi_result = translate_plant_info(test_info, "hi")
    print("SUCCESS: Hindi translation successful!")
    print(f"  Number of keys: {len(hindi_result)}")
    print(f"  First key: {list(hindi_result.keys())[0] if hindi_result else 'None'}")
    
    print("\nSUCCESS: All translation tests passed!")
    print("\nIMPORTANT: Restart your Flask backend server for changes to take effect!")
    print("   Stop the server (Ctrl+C) and run: python app.py")
    
except Exception as e:
    print(f"ERROR: Translation test failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

