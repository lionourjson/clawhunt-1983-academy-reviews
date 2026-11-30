# 课程评价接口

实现 `POST`、`PUT`、`GET /api/mini/academy/enrollments/{id}/review`。使用 Python 3.11+、FastAPI、SQLAlchemy 2、Alembic 与 PostgreSQL 16。数据均为虚构样例。

## 复跑

需安装 Python 3.11+、Docker Compose 和 Git。测试默认连接本机 PostgreSQL（`PGHOST`=`127.0.0.1`、`PGPORT`=`5432`、`PGUSER`=`postgres`，无密码）；存在自定义登录配置时通过 `PGUSER`、`PGPASSWORD`、`PGHOST`、`PGPORT` 环境变量覆盖。密码不写入仓库或测试 fixture。也可分别用 `APP_DATABASE_ADMIN_URL`、`APP_DATABASE_TEST_URL` 指定管理库和隔离测试库连接串。

```bash
git clone https://github.com/lionourjson/clawhunt-1983-academy-reviews.git
cd clawhunt-1983-academy-reviews
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
# macOS/Linux: source .venv/bin/activate
docker compose up -d db
# Windows PowerShell:
$env:APP_DATABASE_URL = 'postgresql+psycopg://{0}:{1}@{2}:{3}/clawhunt_1983_test' -f $env:PGUSER, $env:PGPASSWORD, $env:PGHOST, $env:PGPORT
$env:APP_DATABASE_ADMIN_URL = 'postgresql+psycopg://{0}:{1}@{2}:{3}/postgres' -f $env:PGUSER, $env:PGPASSWORD, $env:PGHOST, $env:PGPORT
$env:APP_DATABASE_TEST_URL = 'postgresql+psycopg://{0}:{1}@{2}:{3}/clawhunt_1983_test' -f $env:PGUSER, $env:PGPASSWORD, $env:PGHOST, $env:PGPORT
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m pytest -v
```

在 macOS/Linux 上先运行 `python3.11 -m venv .venv`，将虚拟环境 Python 路径替换为 `.venv/bin/python`，并用 shell 的 `export` 设置上述三个 `APP_DATABASE_*_URL` 变量。所有连接串仅从环境变量读取。测试自动创建环境变量指定的独立测试库（需管理员连接权限），执行 Alembic migration，并用 PostgreSQL 事务回滚隔离每个测试；测试不会使用 SQLite。

## 接口

所有请求要求 `X-Org-Id`、`X-Site-Id`、`X-User-Id` 请求头。身份头由上游认证网关注入；生产接入时将 `identity` 依赖替换为平台认证依赖。查询始终带 org、site 过滤；跨组织报名不暴露存在性（404），本人不匹配或学习状态非 `completed` 返回 403。

- `POST /api/mini/academy/enrollments/{id}/review`：报名须属于当前身份且状态为 `completed`；课期结束后 14 天以内（含边界）可提交。重复提交 409。
- `PUT /api/mini/academy/enrollments/{id}/review`：创建后 24 小时以内仅允许修改一次。
- `GET /api/mini/academy/enrollments/{id}/review`：读取本人报名的评价。
- 评分为严格整数 1–5；评价文字最多 300 字；标签来自预设短语，去重后最多 5 个；未知字段与错误类型拒绝。
- 本地敏感词桩命中时状态为 `pending`，否则为 `visible`。本地示例词为虚构测试值；接入平台内容安全服务时替换 `app/moderation.py`。
- 成功 POST/PUT 在同一数据库事务写入 `academy.review.changed` outbox 记录，负载含汇总重算标记。消费者不在本单范围；集成时由可靠 outbox worker 发布事件并触发汇总重算。

## 范围与验收对照

| 要求 | 实现与测试 |
| --- | --- |
| POST、PUT、GET 评价接口 | `app/main.py`；`tests/test_reviews.py` 中提交、修改、读取用例 |
| 仅本人且学习记录 completed 可评价 | `get_enrollment`；`test_absent_enrollment_cannot_submit_review`、`test_other_member_is_forbidden` |
| 14 天时间窗，超期返回指定冲突码 | `enforce_window`；`test_review_window_expired_on_day_15`、`test_review_window_includes_exact_14_day_boundary` |
| 一人一评，重复 POST 冲突 | `uq_academy_review_enrollment_tenant` 数据库唯一约束与报名行锁；`test_repeat_post_conflicts_and_does_not_duplicate_event` |
| 24 小时内仅可修改一次 | `update_review`；`test_put_is_allowed_once_and_get_returns_review`、`test_put_after_25_hours_is_immutable` |
| 评分、comment、tags、is_anonymous 参数约束 | `app/schemas.py`；参数化校验测试和 300 字/5 标签边界测试 |
| 敏感词状态与变更事件 | `app/moderation.py`、`app/events.py`；pending/visible 与 outbox 断言 |
| PostgreSQL 评价模型及 Alembic 迁移 | `app/models/`、`alembic/versions/0001_academy_reviews.py`；pytest 会应用迁移 |
| 上游 S3-MINI 对接 | `Enrollment` 是本地接口桩模型；将其查询替换为上游报名服务适配器，身份由认证网关注入 |

### 验收标准（逐字）

1. “absent 状态的报名提交评价返回 403（测试通过）” — `test_absent_enrollment_cannot_submit_review` 断言状态码为 403、错误码为 `ACAD_REVIEW_NOT_COMPLETED`。
2. “课期结束第 15 天提交返回 409 与 ACAD_REVIEW_WINDOW_CLOSED（测试通过）” — `test_review_window_expired_on_day_15` 断言状态码为 409、detail code 完全匹配。
3. “命中敏感词的评价 status=pending（测试通过）” — `test_sensitive_comment_is_pending_and_emits_recalc_event` 断言响应状态为 pending，并断言 outbox 事件触发汇总重算。
4. “提交 25 小时后 PUT 修改返回 409（测试通过）” — `test_put_after_25_hours_is_immutable` 断言状态码为 409、错误码为 `ACAD_REVIEW_IMMUTABLE`。

## 边界与隔离

覆盖空请求、评分上下界及越界、布尔值冒充数字、可选评分越界、comment 300/301 字、标签 5/6 个、重复和未知标签、匿名字段类型、额外字段、缺失身份、非法 UUID、跨组织及他人身份、非 completed 状态、时间窗 14 天边界与第 15 天、顺序和两个并发请求的重复提交、重复修改、超时修改。PostgreSQL 唯一约束保护并发重复提交，报名行 `FOR UPDATE` 串行化同一报名写操作。评价与 outbox 记录处于同一事务，数据库失败时一起回滚。无文件上传或缓存，不适用对应限制。未实现 UI、学院其他接口、外部敏感词服务、真实事件消费者或私有云部署。

所有模型带 UUID、org_id、site_id、created_at、created_by、updated_at 和 deleted_at。配置、数据库地址、用户与密码均从环境变量读取。fixture 使用虚构报名、用户和组织数据。

## 实际测试记录

实测环境：Windows x64、Python 3.11.18、PostgreSQL 16.10；FastAPI 0.118.0、SQLAlchemy 2.0.44、Alembic 1.16.5、psycopg 3.2.10、Pydantic 2.12.3、pytest 8.4.2。最终全量验证执行 `.venv/Scripts/python.exe -m pytest -v --disable-warnings`；日常完整复跑可用 `.venv/Scripts/python.exe -m pytest -v`（Linux/macOS 为 `.venv/bin/python -m pytest -v`）。

本次真实 pytest 输出末尾：

```text
tests/test_reviews.py::test_concurrent_posts_create_one_review_and_one_event PASSED [100%]

======================== 24 passed, 1 warning in 0.41s ========================
```

唯一 warning 来自 Starlette 测试客户端调用 anyio 的弃用接口；没有测试失败。依赖版本固定于 `requirements.txt`。