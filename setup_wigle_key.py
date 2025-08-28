#!/usr/bin/env python3
import sys
from secure_credentials import SecureCredentialManager

def main():
    print("🔐 WiGLE API Key Setup")
    print("=" * 50)
    
    # Initialize credential manager
    cred_manager = SecureCredentialManager()
    
    # Your WiGLE API key
    api_key = "47bb2a8f3bce896e38eeaa92e31c9893"
    
    # Store the credential securely
    cred_manager.store_credential('wigle', 'encoded_token', api_key)
    
    print(f"✅ WiGLE API key stored securely!")
    print(f"   Key: {api_key[:8]}...{api_key[-4:]}")
    print("\n📝 The key is now encrypted and stored in cyt_credentials.enc")
    print("   You'll be prompted for the master password when running analysis tools.")
    
    # Verify it was stored correctly
    test_key = cred_manager.get_wigle_token()
    if test_key == api_key:
        print("\n✅ Verification successful - key retrieved correctly!")
    else:
        print("\n❌ Verification failed - please try again")
        sys.exit(1)

if __name__ == "__main__":
    main()