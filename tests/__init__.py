import os
import sys

# Tests import the package straight from the skill folder, the same copy the skill runs.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "figma-reader", "scripts"))
