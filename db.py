import os
import json
import threading

# Dynamic per-file lock dictionary to synchronize reads and writes per-file.
# This prevents different files (e.g. orders.json and crm_cases.json) from blocking each other.
_file_locks = {}
_locks_lock = threading.Lock()  # Lock to synchronize access to the locks dictionary itself

def get_file_lock(file_path):
    with _locks_lock:
        if file_path not in _file_locks:
            _file_locks[file_path] = threading.Lock()
        return _file_locks[file_path]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')

ORDERS_PATH = os.path.join(DATA_DIR, 'orders.json')
CRM_PATH = os.path.join(DATA_DIR, 'crm_cases.json')
KB_PATH = os.path.join(DATA_DIR, 'kb_articles.json')
PAYMENT_CONFIG_PATH = os.path.join(DATA_DIR, 'payment_config.json')

# In-memory caches for static configuration/knowledge base datasets to eliminate disk I/O.
_kb_cache = None
_payment_cache = None

def read_json_file(file_path):
    lock = get_file_lock(file_path)
    with lock:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Database file not found: {file_path}")
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)

def write_json_file(file_path, data):
    lock = get_file_lock(file_path)
    with lock:
        # Write to temporary file first, then rename to ensure atomic write.
        # This prevents corruption of the database file if the write is interrupted.
        temp_path = file_path + '.tmp'
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        if os.path.exists(file_path):
            os.remove(file_path)
        os.rename(temp_path, file_path)

def load_orders():
    return read_json_file(ORDERS_PATH)

def save_orders(orders_data):
    write_json_file(ORDERS_PATH, orders_data)

def load_crm():
    return read_json_file(CRM_PATH)

def save_crm(crm_data):
    write_json_file(CRM_PATH, crm_data)

def load_kb():
    global _kb_cache
    if _kb_cache is None:
        # Pre-load/cache static Knowledge Base articles
        _kb_cache = read_json_file(KB_PATH)
    return _kb_cache

def load_payment_config():
    global _payment_cache
    if _payment_cache is None:
        # Pre-load/cache static payment settings
        _payment_cache = read_json_file(PAYMENT_CONFIG_PATH)
    return _payment_cache
