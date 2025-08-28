#!/usr/bin/env python3
"""
DEPRECATED: This script has been replaced by wigle_manager.py

Please use the new unified WiGLE token manager instead:
  python3 wigle_manager.py --setup
"""

import sys

def main():
    print("\n⚠️  DEPRECATED SCRIPT")
    print("=" * 50)
    print("This script has been replaced by the new WiGLE Manager.")
    print("\nPlease use one of the following commands instead:")
    print("\n  python3 wigle_manager.py --setup    # Interactive setup")
    print("  python3 wigle_manager.py --status   # Check configuration")
    print("  python3 wigle_manager.py --migrate  # Migrate from config.json")
    print("  python3 wigle_manager.py --test     # Test your token")
    print("\nThe new manager provides:")
    print("  ✅ Secure encrypted storage")
    print("  ✅ No hardcoded credentials")
    print("  ✅ Token validation")
    print("  ✅ System keyring integration")
    print("  ✅ Automatic migration support")
    
    sys.exit(1)

if __name__ == "__main__":
    main()