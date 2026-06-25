"""
测试脚本 — 验证 v5.0 核心模块的基本逻辑
不依赖 streamlit，仅测试 Python 代码逻辑
"""
import sys
import os

# 设置控制台编码为 UTF-8（Windows）
if os.name == 'nt':
    os.environ['PYTHONIOENCODING'] = 'utf-8'

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("v5.0 Core Module Test")
print("=" * 60)

# 测试1: 配置模块
print("\n[Test 1] Config Module...")
try:
    import config
    print(f"  [OK] School Name: {config.SCHOOL_NAME}")
    print(f"  [OK] Grade Name: {config.GRADE_NAME}")
    print(f"  [OK] Class Count: {config.CLASS_COUNT}")
    print(f"  [OK] Subject Count: {len(config.SUBJECTS)}")
    print(f"  [OK] DB Path: {config.DB_PATH}")
except Exception as e:
    print(f"  [FAIL] Config Module Failed: {e}")
    sys.exit(1)

# 测试2: 工具模块
print("\n[Test 2] Utils Module...")
try:
    from utils.logger import get_logger
    logger = get_logger()
    print("  [OK] Logger Module Loaded")
    
    from utils.crypto import encrypt_api_key, decrypt_api_key
    test_key = "sk-test123456"
    encrypted = encrypt_api_key(test_key)
    decrypted = decrypt_api_key(encrypted)
    if decrypted == test_key:
        print("  [OK] Crypto Module Works")
    else:
        print("  [FAIL] Crypto Module Decryption Failed")
except Exception as e:
    print(f"  [FAIL] Utils Module Failed: {e}")
    import traceback
    traceback.print_exc()

# 测试3: 认证模块
print("\n[Test 3] Auth Module...")
try:
    from modules import auth
    print(f"  [OK] bcrypt Available: {auth._BCRYPT_AVAILABLE}")
    
    # 测试密码哈希
    if auth._BCRYPT_AVAILABLE:
        hash_val = auth._hash_password_bcrypt("test123")
        print(f"  [OK] bcrypt Hash Success: {hash_val[:20]}...")
    else:
        hash_val, salt = auth._hash_password_sha256("test123")
        print("  [OK] SHA256 Hash Success")
    
    print("  [OK] Auth Module Loaded")
except Exception as e:
    print(f"  [FAIL] Auth Module Failed: {e}")
    import traceback
    traceback.print_exc()

# 测试4: 数据库模块
print("\n[Test 4] Database Module...")
try:
    from modules import data_loader
    
    # 初始化数据库
    data_loader.init_database()
    print("  [OK] Database Initialized")
    
    # 获取考试列表
    exams = data_loader.get_exam_list()
    print(f"  [OK] Exam List: {len(exams)} records")
    
    print("  [OK] Database Module Works")
except Exception as e:
    print(f"  [FAIL] Database Module Failed: {e}")
    import traceback
    traceback.print_exc()

# 测试5: AI 模块
print("\n[Test 5] AI Module...")
try:
    from modules import ai_providers
    
    # 检查必需函数
    funcs = ['call_ai_intelligent', 'call_ai_with_timeout', 'get_ai_mode', 'save_ai_settings']
    for fn in funcs:
        if hasattr(ai_providers, fn):
            print(f"  [OK] {fn}: Exists")
        else:
            print(f"  [FAIL] {fn}: Missing")
    
    print("  [OK] AI Module Loaded")
except Exception as e:
    print(f"  [FAIL] AI Module Failed: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 60)
print("Test Completed")
print("=" * 60)
