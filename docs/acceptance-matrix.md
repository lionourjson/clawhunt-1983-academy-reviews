# #1983 验收矩阵

本页将简报中的验收标准对应到接口测试。测试通过记录：Python 3.11.18、PostgreSQL 16.10、锁定依赖；`24 passed, 1 warning`。

| 验收标准（逐字） | 测试及断言 |
| --- | --- |
| absent 状态的报名提交评价返回 403（测试通过） | `test_absent_enrollment_cannot_submit_review` 断言 HTTP 403 和 `ACAD_REVIEW_NOT_COMPLETED`。 |
| 课期结束第 15 天提交返回 409 与 ACAD_REVIEW_WINDOW_CLOSED（测试通过） | `test_review_window_expired_on_day_15` 断言 HTTP 409 与 `ACAD_REVIEW_WINDOW_CLOSED`。 |
| 命中敏感词的评价 status=pending（测试通过） | `test_sensitive_comment_is_pending_and_emits_recalc_event` 断言 `pending`，并检查 `academy.review.changed` outbox 负载中的 `recalculate_summary` 为 true。 |
| 提交 25 小时后 PUT 修改返回 409（测试通过） | `test_put_after_25_hours_is_immutable` 断言 HTTP 409 和 `ACAD_REVIEW_IMMUTABLE`。 |

## 附加场景

- `test_review_window_includes_exact_14_day_boundary` 检查第 14 天边界仍可提交。
- `test_other_member_is_forbidden` 与 `test_cross_org_enrollment_is_not_disclosed` 检查调用者和组织隔离。
- `test_repeat_post_conflicts_and_does_not_duplicate_event` 检查顺序重复 POST；`test_concurrent_posts_create_one_review_and_one_event` 并发提交两次并断言仅产生一份评价和一条事件。
- `test_put_is_allowed_once_and_get_returns_review` 检查 PUT 单次限制、GET 响应和更新事件。
- 参数化请求测试检查评分、布尔类型、评论长度、标签数量与成员、未知字段和类型异常。
- 本项目是接口，不含可视页面；验收证据以真实 PostgreSQL 测试断言与 pytest 输出提供。
