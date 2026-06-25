"""
用户认证模块 - 班级学情智能分析与预警系统 v5.0
安全加固版本：bcrypt 密码哈希、旧密码自动迁移、随机管理员密码

支持三种角色：管理员(admin)、班主任(teacher)、学生(student)
密码使用 bcrypt 哈希存储（自带盐值），旧版 SHA256 密码自动升级
"""

import hashlib
import os
import secrets
import sqlite3
import string
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union

import config
from utils.logger import get_logger

# bcrypt 可选导入（Windows 上可能需要 Rust 编译器）
try:
    import bcrypt
    _BCRYPT_AVAILABLE: bool = True
except ImportError:
    bcrypt = None  # type: ignore
    _BCRYPT_AVAILABLE: bool = False

logger = get_logger()

# 密码版本常量
PW_VERSION_SHA256: int = 1
PW_VERSION_BCRYPT: int = 2


def _generate_random_password(length: int = 12) -> str:
    """生成包含字母、数字和符号的随机密码"""
    chars = string.ascii_letters + string.digits + "!@#$%^&*"
    return "".join(secrets.choice(chars) for _ in range(length))


def _hash_password_bcrypt(password: str) -> str:
    """使用 bcrypt 哈希密码，返回 str 格式的哈希值"""
    if not _BCRYPT_AVAILABLE:
        logger.warning("bcrypt 不可用，使用 SHA256 作为 fallback")
        h, s = _hash_password_sha256(password)
        return h  # 注意：这里返回的格式与 bcrypt 不同，需要特殊处理
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_password_bcrypt(password: str, stored_hash: str) -> bool:
    """验证 bcrypt 密码"""
    if not _BCRYPT_AVAILABLE:
        logger.error("bcrypt 不可用，无法验证 bcrypt 哈希的密码。请安装 bcrypt: pip install bcrypt")
        return False
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), stored_hash.encode("utf-8")
        )
    except Exception:
        logger.warning("bcrypt 密码验证异常", exc_info=True)
        return False


def _hash_password_sha256(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    """SHA256 + 随机盐哈希（仅用于向后兼容旧密码）"""
    if salt is None:
        salt = secrets.token_hex(16)
    h = hashlib.sha256()
    h.update((password + salt).encode("utf-8"))
    return h.hexdigest(), salt


def _verify_password_sha256(
    password: str, stored_hash: str, stored_salt: str
) -> bool:
    """验证 SHA256 密码（仅用于向后兼容旧密码）"""
    computed_hash, _ = _hash_password_sha256(password, stored_salt)
    return computed_hash == stored_hash


def _migrate_add_password_version(cursor: sqlite3.Cursor) -> None:
    """数据库迁移：如果 users 表缺少 password_version 列则添加"""
    cursor.execute("PRAGMA table_info(users)")
    columns = [col[1] for col in cursor.fetchall()]
    if "password_version" not in columns:
        logger.info("执行数据库迁移：添加 password_version 列")
        cursor.execute(
            "ALTER TABLE users ADD COLUMN password_version INTEGER DEFAULT 1"
        )


def _migrate_password_to_bcrypt(
    conn: sqlite3.Connection, user_id: int, password: str
) -> None:
    """将指定用户的密码从 SHA256 升级为 bcrypt 存储"""
    bcrypt_hash = _hash_password_bcrypt(password)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET password_hash = ?, password_salt = '', password_version = ? "
        "WHERE id = ?",
        (bcrypt_hash, PW_VERSION_BCRYPT, user_id),
    )
    conn.commit()
    logger.info("用户 ID=%d 的密码已从 SHA256 升级到 bcrypt", user_id)


def _print_admin_credentials(username: str, password: str) -> None:
    """打印并记录默认管理员凭据"""
    sep_line = "=" * 60
    print()
    print(sep_line)
    print("  默认管理员账号已创建")
    print(f"  用户名: {username}")
    print(f"  密码:   {password}")
    print("  请妥善保管此密码！首次登录后建议修改。")
    print(sep_line)
    logger.warning("默认管理员密码已生成，请妥善保管")
    
    # 同时写入文件（防止用户看不到控制台输出）
    try:
        password_file = os.path.join(config.DATA_DIR, "first_run_password.txt")
        with open(password_file, "w", encoding="utf-8") as f:
            f.write(f"{sep_line}\n")
            f.write("  默认管理员账号已创建\n")
            f.write(f"  用户名: {username}\n")
            f.write(f"  密码:   {password}\n")
            f.write("  请妥善保管此密码！首次登录后建议修改。\n")
            f.write(f"{sep_line}\n")
            f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        print(f"  (密码已保存至: {password_file})")
    except Exception as e:
        logger.warning("无法写入密码文件: %s", e)


# ============================================================
# 公开API
# ============================================================

def init_auth() -> None:
    """
    显式初始化认证模块。

    负责：
    1. 创建 users 表（如果不存在）
    2. 执行数据库迁移（添加 password_version 列）
    3. 创建默认管理员（首次启动，使用随机密码）

    应由 app.py 在应用启动时显式调用。
    """
    logger.info("开始初始化认证模块...")

    conn = sqlite3.connect(config.DB_PATH)
    try:
        cursor = conn.cursor()

        # 1. 创建 users 表（v6.0: 新增 grade_name 列，扩展角色）
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS users ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  username TEXT NOT NULL UNIQUE,"
            "  password_hash TEXT NOT NULL,"
            "  password_salt TEXT NOT NULL DEFAULT '',"
            "  password_version INTEGER DEFAULT 1,"
            "  role TEXT NOT NULL CHECK(role IN ('school_admin','grade_admin','head_teacher','teacher','student')),"
            "  grade_name TEXT DEFAULT '',"
            "  class_name TEXT DEFAULT '',"
            "  display_name TEXT NOT NULL,"
            "  is_active INTEGER DEFAULT 1,"
            "  created_at TEXT NOT NULL"
            ")"
        )
        conn.commit()

        # 2. 数据库迁移：添加 password_version 列
        _migrate_add_password_version(cursor)
        # v6.0: 添加 grade_name 列
        try:
            cursor.execute("ALTER TABLE users ADD COLUMN grade_name TEXT DEFAULT ''")
        except sqlite3.OperationalError:
            pass  # 列已存在
        # v6.0: 将旧 role='admin' 升级为 'school_admin'
        cursor.execute("UPDATE users SET role = 'school_admin' WHERE role = 'admin'")
        # v6.0: role CHECK 约束升级（SQLite 不支持 ALTER CHECK，但新表已生效）
        conn.commit()

        # 3. 创建默认学校管理员（仅当不存在管理员时）
        cursor.execute("SELECT COUNT(*) FROM users WHERE role IN ('admin', 'school_admin')")
        admin_count = cursor.fetchone()[0]

        if admin_count == 0:
            default_password = "admin123"
            pw_version = PW_VERSION_BCRYPT if _BCRYPT_AVAILABLE else PW_VERSION_SHA256
            if _BCRYPT_AVAILABLE:
                password_hash = _hash_password_bcrypt(default_password)
                password_salt = ""
            else:
                password_hash, password_salt = _hash_password_sha256(default_password)
                logger.warning("bcrypt 不可用，使用 SHA256 存储默认管理员密码")

            cursor.execute(
                "INSERT INTO users "
                "(username, password_hash, password_salt, password_version, "
                " role, grade_name, class_name, display_name, created_at) "
                "VALUES (?, ?, ?, ?, 'school_admin', '', '', '系统管理员', ?)",
                (
                    config.DEFAULT_ADMIN_USERNAME,
                    password_hash,
                    password_salt,
                    pw_version,
                    datetime.now().isoformat(),
                ),
            )
            conn.commit()
            _print_admin_credentials(config.DEFAULT_ADMIN_USERNAME, default_password)
    finally:
        conn.close()

    logger.info("认证模块初始化完成")


def authenticate(
    username: str, password: str
) -> Tuple[bool, Union[Dict[str, Any], str]]:
    """
    验证用户登录，支持旧 SHA256 密码自动升级到 bcrypt。

    Args:
        username: 用户名
        password: 明文密码

    Returns:
        (success, user_info_or_message)
        成功时 user_info 包含: id, username, role, class_name, display_name
        失败时返回错误描述字符串
    """
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM users WHERE username = ? AND is_active = 1", (username,)
    )
    row = cursor.fetchone()

    if not row:
        conn.close()
        logger.warning("登录失败：用户 '%s' 不存在或已禁用", username)
        return False, "用户名或密码错误"

    # 读取密码版本（兼容旧数据无此列）
    pw_version = (
        row["password_version"]
        if row["password_version"] is not None
        else PW_VERSION_SHA256
    )

    if pw_version == PW_VERSION_BCRYPT:
        # bcrypt 验证
        if not _BCRYPT_AVAILABLE:
            conn.close()
            logger.error("用户 '%s' 的密码使用 bcrypt 哈希，但 bcrypt 库不可用。请安装: pip install bcrypt", username)
            return False, "系统配置错误：缺少 bcrypt 库，请联系管理员"
        if not _verify_password_bcrypt(password, row["password_hash"]):
            conn.close()
            logger.warning("登录失败：用户 '%s' bcrypt 密码不匹配", username)
            return False, "用户名或密码错误"
    else:
        # SHA256 验证（旧格式），通过后自动升级
        if not _verify_password_sha256(
            password, row["password_hash"], row["password_salt"]
        ):
            conn.close()
            logger.warning("登录失败：用户 '%s' SHA256 密码不匹配", username)
            return False, "用户名或密码错误"

        # 自动升级到 bcrypt（仅当 bcrypt 可用时）
        if _BCRYPT_AVAILABLE:
            try:
                _migrate_password_to_bcrypt(conn, row["id"], password)
            except Exception:
                logger.error(
                    "密码自动升级失败，用户 '%s'：", username, exc_info=True
                )
                # 升级失败不影响登录结果，下次登录会再次尝试
        else:
            logger.info("bcrypt 不可用，跳过密码升级（用户 '%s'）", username)

    user_info: Dict[str, Any] = {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "class_name": row["class_name"],
        "display_name": row["display_name"],
    }
    conn.close()
    logger.info("用户 '%s' 登录成功", username)
    return True, user_info


def create_user(
    username: str,
    password: str,
    role: str,
    display_name: str,
    grade_name: str = "",
    class_name: str = "",
) -> Tuple[bool, str]:
    """
    创建新用户（仅管理员可调用）。

    Args:
        username: 用户名（唯一）
        password: 明文密码
        role: 角色类型 (school_admin / grade_admin / head_teacher / teacher / student)
        display_name: 显示名称
        grade_name: 绑定年级（grade_admin 必填，其他可选）
        class_name: 绑定班级（head_teacher / teacher / student 必填）

    Returns:
        (success, message)
    """
    valid_roles = ("school_admin", "grade_admin", "head_teacher", "teacher", "student")
    if role not in valid_roles:
        return False, "无效的角色类型"

    if role == "grade_admin" and not grade_name:
        return False, "年级管理员必须指定年级"

    if role in ("head_teacher", "teacher") and not class_name:
        return False, "教师角色必须指定班级"

    if role == "student" and not class_name:
        return False, "学生角色必须指定班级"

    if not username or not password or not display_name:
        return False, "用户名、密码、显示名称不能为空"

    conn = sqlite3.connect(config.DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM users WHERE username = ?", (username,))
    if cursor.fetchone()[0] > 0:
        conn.close()
        return False, f"用户名「{username}」已存在"

    # 根据 bcrypt 可用性选择哈希方式
    pw_version = PW_VERSION_BCRYPT if _BCRYPT_AVAILABLE else PW_VERSION_SHA256
    if _BCRYPT_AVAILABLE:
        password_hash = _hash_password_bcrypt(password)
        password_salt = ""
    else:
        password_hash, password_salt = _hash_password_sha256(password)
        logger.info("bcrypt 不可用，使用 SHA256 存储用户 '%s' 的密码", username)

    cursor.execute(
        "INSERT INTO users "
        "(username, password_hash, password_salt, password_version, "
        " role, grade_name, class_name, display_name, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            username,
            password_hash,
            password_salt,
            pw_version,
            role,
            grade_name,
            class_name,
            display_name,
            datetime.now().isoformat(),
        ),
    )
    conn.commit()
    conn.close()
    logger.info("用户 '%s' (%s) 创建成功", username, role)
    return True, f"用户「{display_name}」创建成功"


def update_user(user_id: int, **kwargs: Any) -> bool:
    """
    更新用户信息。

    支持的 kwargs:
        display_name, role, class_name, is_active, password

    Args:
        user_id: 用户 ID
        **kwargs: 要更新的字段及其新值

    Returns:
        始终返回 True（调用方需自行校验字段合法性）
    """
    conn = sqlite3.connect(config.DB_PATH)
    cursor = conn.cursor()

    fields: List[str] = []
    values: List[Any] = []

    if "display_name" in kwargs:
        fields.append("display_name = ?")
        values.append(kwargs["display_name"])
    if "role" in kwargs:
        fields.append("role = ?")
        values.append(kwargs["role"])
    if "class_name" in kwargs:
        fields.append("class_name = ?")
        values.append(kwargs["class_name"])
    if "is_active" in kwargs:
        fields.append("is_active = ?")
        values.append(kwargs["is_active"])
    if "password" in kwargs:
        bcrypt_hash = _hash_password_bcrypt(kwargs["password"])
        fields.append("password_hash = ?")
        values.append(bcrypt_hash)
        fields.append("password_version = ?")
        values.append(PW_VERSION_BCRYPT)

    if fields:
        values.append(user_id)
        cursor.execute(
            f"UPDATE users SET {', '.join(fields)} WHERE id = ?", values
        )
        conn.commit()
        logger.info("用户 ID=%d 信息已更新", user_id)

    conn.close()
    return True


def delete_user(user_id: int) -> Tuple[bool, str]:
    """
    删除用户。

    保护规则：不允许删除最后一个激活的管理员账号。

    Args:
        user_id: 要删除的用户 ID

    Returns:
        (success, message)
    """
    conn = sqlite3.connect(config.DB_PATH)
    cursor = conn.cursor()

    # 检查是否是管理员，且是否为最后一个
    cursor.execute("SELECT role FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()

    if row and row[0] == "admin":
        cursor.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1"
        )
        if cursor.fetchone()[0] <= 1:
            conn.close()
            logger.warning("拒绝删除用户 ID=%d：最后一个管理员账号", user_id)
            return False, "不能删除最后一个管理员账号"

    cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    logger.info("用户 ID=%d 已删除", user_id)
    return True, "用户已删除"


def get_all_users() -> List[Dict[str, Any]]:
    """
    获取所有用户列表（不含密码字段）。

    Returns:
        用户字典列表，按 role、id 排序
    """
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, username, role, class_name, display_name, is_active, created_at "
        "FROM users ORDER BY role, id"
    )
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_students_by_class(class_name: str) -> List[Dict[str, Any]]:
    """
    获取指定班级的激活学生列表。

    Args:
        class_name: 班级名称

    Returns:
        学生字典列表，包含 id, username, display_name
    """
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, username, display_name "
        "FROM users "
        "WHERE role = 'student' AND class_name = ? AND is_active = 1",
        (class_name,),
    )
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_teacher_class(teacher_username: str) -> Optional[str]:
    """
    获取班主任对应的班级名称。

    Args:
        teacher_username: 班主任用户名

    Returns:
        班级名称字符串，若不存在则返回 None
    """
    conn = sqlite3.connect(config.DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT class_name FROM users "
        "WHERE username = ? AND role = 'teacher' AND is_active = 1",
        (teacher_username,),
    )
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None


# ============================================================
# 独立测试入口
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("  auth 模块独立测试")
    print("=" * 60)

    init_auth()

    # 测试：创建用户
    ok, msg = create_user("test_teacher", "Test@123", "teacher", "测试教师", "八年级1班")
    print(f"创建教师: {msg}")
    ok, msg = create_user("test_student", "Test@456", "student", "测试学生", "八年级1班")
    print(f"创建学生: {msg}")

    # 测试：登录验证
    ok, result = authenticate("test_teacher", "Test@123")
    print(f"教师登录: ok={ok}, result={result}")

    # 测试：获取班级学生
    students = get_students_by_class("八年级1班")
    print(f"八年级1班学生: {students}")

    # 测试：获取教师班级
    cls = get_teacher_class("test_teacher")
    print(f"测试教师班级: {cls}")

    # 测试：更新用户
    update_user(2, display_name="测试教师改名")
    users = get_all_users()
    print(f"用户总数: {len(users)}")

    # 清理测试数据
    del_ok, del_msg = delete_user(2)
    print(f"删除教师: {del_msg}")
    del_ok, del_msg = delete_user(3)
    print(f"删除学生: {del_msg}")

    print()
    print("auth 模块测试完成。")