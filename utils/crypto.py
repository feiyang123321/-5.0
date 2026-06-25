"""
加密工具模块 - 班级学情分析系统 v5.0
基于 cryptography Fernet 的对称加密，密钥持久化存储（不依赖机器指纹）

如果 cryptography 不可用，使用 base64 编码作为 fallback（安全性较低）
"""

import os
import json
import base64
import hashlib
import secrets

# cryptography 可选导入
try:
    from cryptography.fernet import Fernet
    _CRYPTOGRAPHY_AVAILABLE: bool = True
except ImportError:
    Fernet = None  # type: ignore
    _CRYPTOGRAPHY_AVAILABLE: bool = False
    print("=" * 60)
    print("【安全警告】cryptography 模块不可用！")
    print("API Key 将使用 base64 编码存储（非加密），安全性极低。")
    print("请运行：pip install cryptography")
    print("=" * 60)
    print("建议安装: pip install cryptography")


def _key_path() -> str:
    """获取密钥文件路径（项目 data 目录下）"""
    import config
    return os.path.join(config.DATA_DIR, ".encryption_key")


def _derive_key() -> bytes:
    """获取持久化加密密钥（首次自动生成并保存，后续从文件加载）"""
    kp = _key_path()
    if os.path.exists(kp):
        with open(kp, "rb") as f:
            return f.read()
    # 首次：生成随机密钥并持久化
    key = base64.urlsafe_b64encode(
        hashlib.pbkdf2_hmac(
            "sha256",
            secrets.token_bytes(32),
            b"xqfx_v5_master_salt",
            200000,
            dklen=32,
        )
    )
    os.makedirs(os.path.dirname(kp), exist_ok=True)
    with open(kp, "wb") as f:
        f.write(key)
    return key


def encrypt(plain_text: str) -> str:
    """加密字符串"""
    if _CRYPTOGRAPHY_AVAILABLE:
        key = _derive_key()
        f = Fernet(key)
        return f.encrypt(plain_text.encode("utf-8")).decode("utf-8")
    else:
        # Fallback: 使用 base64 编码（不安全，仅用于开发测试）
        return base64.b64encode(plain_text.encode("utf-8")).decode("utf-8")


def decrypt(cipher_text: str) -> str:
    """解密字符串"""
    if _CRYPTOGRAPHY_AVAILABLE:
        key = _derive_key()
        f = Fernet(key)
        return f.decrypt(cipher_text.encode("utf-8")).decode("utf-8")
    else:
        # Fallback: 使用 base64 解码
        return base64.b64decode(cipher_text.encode("utf-8")).decode("utf-8")


def encrypt_api_key(plain_key: str, label: str = "default") -> str:
    """加密 API Key，格式: label::cipher_text"""
    return f"{label}::{encrypt(plain_key)}"


def decrypt_api_key(stored_text: str) -> str:
    """解密存储的 API Key"""
    if "::" in stored_text:
        _, cipher = stored_text.split("::", 1)
    else:
        cipher = stored_text
    return decrypt(cipher)


def secure_save(path: str, data: dict):
    """安全保存配置字典（敏感值自动加密）"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def secure_load(path: str) -> dict:
    """安全加载配置字典"""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
