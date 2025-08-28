#!/usr/bin/env python3
"""
WiGLE API Token Manager for CYT
Unified tool for managing WiGLE API credentials securely
"""

import os
import sys
import json
import argparse
import getpass
import base64
import requests
from pathlib import Path
from typing import Optional, Tuple
from secure_credentials import SecureCredentialManager

try:
    import keyring
    KEYRING_AVAILABLE = True
except ImportError:
    KEYRING_AVAILABLE = False
    print("ℹ️  Keyring module not available. Install with: pip3 install keyring")

class WiGLEManager:
    """Manages WiGLE API token storage and validation"""
    
    SERVICE_NAME = "CYT-WiGLE"
    KEYRING_USER = "master_password"
    
    def __init__(self):
        # Set test mode password if in test mode
        if os.environ.get('CYT_TEST_MODE') == 'true' and not os.environ.get('CYT_MASTER_PASSWORD'):
            os.environ['CYT_MASTER_PASSWORD'] = 'test_password_123'
        self.cred_manager = SecureCredentialManager()
        self.config_path = Path("config.json")
        
    def get_master_password(self) -> Optional[str]:
        """Get master password from keyring, environment, or prompt"""
        # Try keyring first
        if KEYRING_AVAILABLE:
            try:
                password = keyring.get_password(self.SERVICE_NAME, self.KEYRING_USER)
                if password:
                    return password
            except Exception:
                pass
        
        # Try environment variable
        password = os.getenv('CYT_MASTER_PASSWORD')
        if password:
            return password
        
        # Prompt user
        try:
            password = getpass.getpass("Enter master password for CYT credentials: ")
            if not password:
                print("❌ Password cannot be empty")
                return None
                
            # Offer to save in keyring
            if KEYRING_AVAILABLE:
                save = input("Save password in system keyring for future use? (y/n): ").lower()
                if save == 'y':
                    try:
                        keyring.set_password(self.SERVICE_NAME, self.KEYRING_USER, password)
                        print("✅ Password saved in system keyring")
                    except Exception as e:
                        print(f"⚠️  Could not save to keyring: {e}")
            
            return password
        except (KeyboardInterrupt, EOFError):
            print("\n❌ Password entry cancelled")
            return None
    
    def validate_token_format(self, token: str) -> bool:
        """Validate WiGLE token format"""
        # WiGLE tokens are typically base64 encoded username:key pairs
        if not token:
            return False
        
        # Check if it looks like a base64 string
        try:
            # Try to decode it
            decoded = base64.b64decode(token)
            # Should contain a colon separator
            if b':' in decoded:
                return True
        except Exception:
            pass
        
        # Also accept raw API keys (32 char hex strings)
        if len(token) == 32 and all(c in '0123456789abcdef' for c in token.lower()):
            return True
            
        return False
    
    def encode_token(self, username: str, api_key: str) -> str:
        """Encode username and API key into WiGLE token format"""
        credentials = f"{username}:{api_key}"
        return base64.b64encode(credentials.encode()).decode()
    
    def test_token(self, token: str) -> Tuple[bool, str]:
        """Test WiGLE API token without consuming credits"""
        headers = {
            'Authorization': f'Basic {token}',
            'Accept': 'application/json'
        }
        
        try:
            # Use the user stats endpoint - doesn't consume API credits
            response = requests.get(
                'https://api.wigle.net/api/v2/stats/user',
                headers=headers,
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                username = data.get('username', 'Unknown')
                return True, f"Token valid for user: {username}"
            elif response.status_code == 401:
                return False, "Invalid token - authentication failed"
            else:
                return False, f"API error: {response.status_code}"
                
        except requests.exceptions.RequestException as e:
            return False, f"Connection error: {str(e)}"
    
    def setup_token(self) -> bool:
        """Interactive token setup"""
        print("\n🔐 WiGLE API Token Setup")
        print("=" * 50)
        
        # Set master password first for checking existing token
        password = self.get_master_password()
        if not password:
            print("❌ Master password is required")
            return False
        os.environ['CYT_MASTER_PASSWORD'] = password
        
        # Check for existing token
        try:
            existing_token = self.cred_manager.get_wigle_token()
            if existing_token:
                print("ℹ️  An existing token is already configured")
                overwrite = input("Do you want to replace it? (y/n): ").lower()
                if overwrite != 'y':
                    print("✅ Keeping existing token")
                    os.environ.pop('CYT_MASTER_PASSWORD', None)
                    return True
        except Exception as e:
            # It's ok if we can't read existing token
            pass
        
        print("\n📝 Enter your WiGLE credentials")
        print("You can find these at: https://wigle.net/account")
        
        choice = input("\nDo you have (1) Username & API Key, or (2) Encoded Token? Enter 1 or 2: ").strip()
        
        if choice == "1":
            username = input("WiGLE Username: ").strip()
            if not username:
                print("❌ Username cannot be empty")
                return False
                
            api_key = getpass.getpass("WiGLE API Key: ").strip()
            if not api_key:
                print("❌ API key cannot be empty")
                return False
            
            # Validate API key format
            if len(api_key) != 32 or not all(c in '0123456789abcdef' for c in api_key.lower()):
                print("⚠️  Warning: API key doesn't match expected format (32 hex characters)")
                proceed = input("Continue anyway? (y/n): ").lower()
                if proceed != 'y':
                    return False
            
            token = self.encode_token(username, api_key)
            print(f"\n✅ Encoded token created for user: {username}")
            
        elif choice == "2":
            token = getpass.getpass("Encoded Token (base64): ").strip()
            if not self.validate_token_format(token):
                print("❌ Invalid token format")
                return False
        else:
            print("❌ Invalid choice")
            return False
        
        # Test the token
        print("\n🔍 Testing token with WiGLE API...")
        success, message = self.test_token(token)
        print(f"{'✅' if success else '❌'} {message}")
        
        if not success:
            save_anyway = input("\nToken test failed. Save anyway? (y/n): ").lower()
            if save_anyway != 'y':
                os.environ.pop('CYT_MASTER_PASSWORD', None)
                return False
        
        # Store the token (password already set in environment)
        try:
            self.cred_manager.store_credential('wigle', 'encoded_token', token)
            print("\n✅ Token stored securely!")
            
            # Clear from environment
            os.environ.pop('CYT_MASTER_PASSWORD', None)
            return True
            
        except Exception as e:
            print(f"❌ Failed to store token: {e}")
            os.environ.pop('CYT_MASTER_PASSWORD', None)
            return False
    
    def check_status(self) -> None:
        """Check current token configuration status"""
        print("\n📊 WiGLE Token Status")
        print("=" * 50)
        
        # Check secure storage
        try:
            token = self.cred_manager.get_wigle_token()
            if token:
                print("✅ Token found in secure storage")
                
                # Test the token
                print("🔍 Testing token validity...")
                success, message = self.test_token(token)
                print(f"{'✅' if success else '❌'} {message}")
            else:
                print("❌ No token in secure storage")
        except Exception as e:
            print(f"⚠️  Could not check secure storage: {e}")
        
        # Check config.json
        if self.config_path.exists():
            with open(self.config_path, 'r') as f:
                config = json.load(f)
            
            if config.get('api_keys', {}).get('wigle'):
                print("\n⚠️  WARNING: Token found in config.json (INSECURE!)")
                print("   Run --migrate to move it to secure storage")
        
        # Check environment
        if os.getenv('WIGLE_API_TOKEN'):
            print("\nℹ️  WIGLE_API_TOKEN environment variable is set")
    
    def migrate_from_config(self) -> bool:
        """Migrate token from config.json to secure storage"""
        if not self.config_path.exists():
            print("❌ config.json not found")
            return False
        
        print("\n🔄 Migrating WiGLE token from config.json")
        print("=" * 50)
        
        with open(self.config_path, 'r') as f:
            config = json.load(f)
        
        wigle_token = config.get('api_keys', {}).get('wigle')
        if not wigle_token:
            print("ℹ️  No WiGLE token found in config.json")
            return True
        
        print(f"📡 Found token in config.json")
        
        # Test the token
        print("🔍 Testing token validity...")
        
        # Check if it needs encoding (raw API key vs encoded token)
        if len(wigle_token) == 32 and all(c in '0123456789abcdef' for c in wigle_token.lower()):
            print("ℹ️  Detected raw API key, need username for encoding")
            try:
                username = input("Enter your WiGLE username: ").strip()
                if not username:
                    print("❌ Username required for raw API key")
                    return False
                token = self.encode_token(username, wigle_token)
            except (EOFError, KeyboardInterrupt):
                print("\n⚠️  Non-interactive mode detected. Cannot prompt for username.")
                print("   For raw API keys, please run interactively or provide encoded token")
                return False
        else:
            token = wigle_token
        
        success, message = self.test_token(token)
        print(f"{'✅' if success else '❌'} {message}")
        
        if not success:
            proceed = input("\nToken test failed. Continue with migration? (y/n): ").lower()
            if proceed != 'y':
                return False
        
        # Set master password for secure storage
        os.environ['CYT_MASTER_PASSWORD'] = self.get_master_password() or ""
        
        try:
            # Store in secure storage
            self.cred_manager.store_credential('wigle', 'encoded_token', token)
            print("✅ Token migrated to secure storage")
            
            # Remove from config.json
            config['api_keys'].pop('wigle', None)
            if not config['api_keys']:
                config.pop('api_keys', None)
            
            # Backup original
            backup_path = self.config_path.with_suffix('.backup')
            with open(backup_path, 'w') as f:
                json.dump(json.loads(open(self.config_path).read()), f, indent=2)
            print(f"💾 Original config backed up to: {backup_path}")
            
            # Save cleaned config
            with open(self.config_path, 'w') as f:
                json.dump(config, f, indent=2)
            print("✅ Removed token from config.json")
            
            # Clear from environment
            os.environ.pop('CYT_MASTER_PASSWORD', None)
            return True
            
        except Exception as e:
            print(f"❌ Migration failed: {e}")
            return False
    
    def remove_token(self) -> bool:
        """Remove stored token"""
        print("\n🗑️  Removing WiGLE token")
        print("=" * 50)
        
        confirm = input("Are you sure you want to remove the stored token? (y/n): ").lower()
        if confirm != 'y':
            print("❌ Cancelled")
            return False
        
        # Set master password for secure storage
        os.environ['CYT_MASTER_PASSWORD'] = self.get_master_password() or ""
        
        try:
            # We need to remove the token by updating the credentials file
            # Since there's no direct remove method, we'll store an empty value
            self.cred_manager.store_credential('wigle', 'encoded_token', '')
            print("✅ Token removed from secure storage")
            
            # Clear from environment
            os.environ.pop('CYT_MASTER_PASSWORD', None)
            
            # Also clear from keyring if present
            if KEYRING_AVAILABLE:
                try:
                    keyring.delete_password(self.SERVICE_NAME, self.KEYRING_USER)
                    print("✅ Master password removed from keyring")
                except Exception:
                    pass
            
            return True
            
        except Exception as e:
            print(f"❌ Failed to remove token: {e}")
            return False

def main():
    parser = argparse.ArgumentParser(
        description='WiGLE API Token Manager for CYT',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --setup          # Interactive token setup
  %(prog)s --status         # Check token configuration
  %(prog)s --migrate        # Migrate token from config.json
  %(prog)s --test           # Test stored token
  %(prog)s --remove         # Remove stored token
        """
    )
    
    parser.add_argument('--setup', action='store_true',
                        help='Interactive token setup wizard')
    parser.add_argument('--status', action='store_true',
                        help='Check current token configuration')
    parser.add_argument('--migrate', action='store_true',
                        help='Migrate token from config.json to secure storage')
    parser.add_argument('--test', action='store_true',
                        help='Test the stored token')
    parser.add_argument('--remove', action='store_true',
                        help='Remove stored token')
    parser.add_argument('--reset', action='store_true',
                        help='Reset credentials (use if password is forgotten)')
    
    args = parser.parse_args()
    
    # Default to status if no args
    if not any(vars(args).values()):
        args.status = True
    
    manager = WiGLEManager()
    
    if args.setup:
        success = manager.setup_token()
        sys.exit(0 if success else 1)
    
    if args.status:
        manager.check_status()
    
    if args.migrate:
        success = manager.migrate_from_config()
        sys.exit(0 if success else 1)
    
    if args.test:
        print("\n🔍 Testing stored token...")
        try:
            token = manager.cred_manager.get_wigle_token()
            if token:
                success, message = manager.test_token(token)
                print(f"{'✅' if success else '❌'} {message}")
                sys.exit(0 if success else 1)
            else:
                print("❌ No token found in secure storage")
                print("   Run --setup to configure a token")
                sys.exit(1)
        except Exception as e:
            print(f"❌ Error: {e}")
            sys.exit(1)
    
    if args.remove:
        success = manager.remove_token()
        sys.exit(0 if success else 1)
    
    if args.reset:
        print("\n🔄 Resetting WiGLE credentials")
        print("=" * 50)
        confirm = input("This will delete all stored credentials. Continue? (y/n): ").lower()
        if confirm == 'y':
            import shutil
            cred_dir = Path("./secure_credentials")
            if cred_dir.exists():
                # Backup first
                backup_dir = Path("./secure_credentials.backup")
                if backup_dir.exists():
                    shutil.rmtree(backup_dir)
                shutil.copytree(cred_dir, backup_dir)
                print(f"💾 Backed up to: {backup_dir}")
                
                # Remove credential files
                for file in ['.encryption_key', 'encrypted_credentials.json']:
                    file_path = cred_dir / file
                    if file_path.exists():
                        file_path.unlink()
                        print(f"🗑️  Removed: {file}")
                
                print("✅ Credentials reset. Run --setup to configure new token.")
            else:
                print("ℹ️  No credentials directory found")
        else:
            print("❌ Reset cancelled")
        sys.exit(0)

if __name__ == '__main__':
    main()