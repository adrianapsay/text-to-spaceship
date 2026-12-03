"""Start the V6 page with the design engine behind it:  cd backend && uv run --frozen python ../v6/serve.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "server"))

from t2s_v6 import serve

serve.main()
