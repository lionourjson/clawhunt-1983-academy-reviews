"""配置全部从环境变量读取，不写死任何密钥或路径。见 .env.example。"""
import os


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default)


APP_ENV = _get("APP_ENV", "dev")

# Business database connection string is supplied by the runtime environment.
DATABASE_URL = _get("APP_DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("APP_DATABASE_URL must be set")

# 测试库管理连接串只从环境变量读取。
DATABASE_ADMIN_URL = _get("APP_DATABASE_ADMIN_URL")

HOST = _get("APP_HOST", "127.0.0.1")
PORT = int(_get("APP_PORT", "8000"))

# 分页上限，防止一次拉全表
DEFAULT_PAGE_SIZE = int(_get("APP_DEFAULT_PAGE_SIZE", "20"))
MAX_PAGE_SIZE = int(_get("APP_MAX_PAGE_SIZE", "100"))
