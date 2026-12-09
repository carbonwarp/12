import sys
from .app import StoreApp

def main():
    return StoreApp().run(sys.argv)

if __name__ == "__main__":
    sys.exit(main())

