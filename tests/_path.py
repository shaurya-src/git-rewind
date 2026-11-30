import os
import sys

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "git-rewind", "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))
