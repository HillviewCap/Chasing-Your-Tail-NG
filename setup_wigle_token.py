#!/usr/bin/env python3
"""
Quick WiGLE Token Setup for CYT GUI
This script properly stores your WiGLE token for use with the GUI in test mode
"""

import os
import sys
import getpass
from secure_credentials import SecureCredentialManager

def main():
    print("🔐 CYT WiGLE Token Setup for GUI")
    print("=" * 50)
    
    # Always use test mode password for GUI compatibility
    os.environ['CYT_TEST_MODE'] = 'true'
    os.environ['CYT_MASTER_PASSWORD'] = 'test_password_123'
    
    print("\nThis will set up your WiGLE API token for use with the CYT GUI.")
    print("The token will be encrypted with the test mode password for GUI compatibility.")
    print()
    
    # Initialize credential manager
    cred_manager = SecureCredentialManager()
    
    # Check for existing token
    try:
        existing_token = cred_manager.get_wigle_token()
        if existing_token:
            print(f"ℹ️  Existing token found: {existing_token[:10]}...")
            overwrite = input("Do you want to replace it? (y/n): ").lower()
            if overwrite != 'y':
                print("✅ Keeping existing token")
                return 0
    except Exception:
        pass
    
    print("\nEnter your WiGLE API credentials")
    print("You can find these at: https://wigle.net/account")
    print()
    
    # Get the encoded token
    token = getpass.getpass("Enter your WiGLE encoded token (base64): ").strip()
    
    if not token:
        print("❌ Token cannot be empty")
        return 1
    
    # Store the token
    try:
        cred_manager.store_credential('wigle', 'encoded_token', token)
        print("\n✅ Token stored successfully!")
        print("The CYT GUI will now be able to use your WiGLE API token.")
        
        # Verify it can be retrieved
        test_token = cred_manager.get_wigle_token()
        if test_token:
            print(f"✅ Verification successful: Token retrieved ({test_token[:10]}...)")
        else:
            print("⚠️  Warning: Could not verify token retrieval")
            
    except Exception as e:
        print(f"❌ Failed to store token: {e}")
        return 1
    
    return 0

if __name__ == '__main__':
    sys.exit(main())