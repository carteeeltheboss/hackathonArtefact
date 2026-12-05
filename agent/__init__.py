"""Banking incident agent (LangGraph)."""
import os
import sys

# The organisers' files (banking_schema, bank_tools) live in banking_data/.
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "banking_data")
if DATA_DIR not in sys.path:
    sys.path.insert(0, DATA_DIR)
