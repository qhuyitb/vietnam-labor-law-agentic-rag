# `api` — backend FastAPI

Trả lời câu hỏi: **hệ thống được phục vụ qua HTTP thế nào?** Package này đóng gói graph agentic
(`agent/graph.py`, `build_agent_graph`) thành service HTTP cho giao diện Next.js (issue #119) và
trang quản trị, kèm tài khoản người dùng, quản lý hội thoại và các nghiệp vụ quản trị (AD01–AD04,
AD06). Backend cung cấp API cho giao diện Next.js.

## Module

| Module | Việc |
|---|---|
| `main.py` | `create_app(runtime)` dựng FastAPI app: handler lỗi chung, lifespan đóng pool khi tắt. `app` ở cuối module là app chạy thật (`uvicorn lawrag.api.main:app`). |
| `chat.py` | `POST /invoke`, `POST /stream` (SSE), `POST /resume`, `POST /resume/stream` (SSE); nhận người đăng nhập (nếu có), kiểm quyền sở hữu hội thoại, rate limit trước khi chạy (kèm hạn mức khách theo cookie khách, hoàn lượt khi lượt đó lỗi); ghi `query_logs` và lịch sử hội thoại khi câu chạy xong. |
| `auth.py` | `/auth/*`: đăng ký (gửi mail xác minh), xác minh email, gửi lại mail xác minh, đăng nhập, đăng xuất, xem và sửa hồ sơ (tên không trùng), đổi mật khẩu, quên và đặt lại mật khẩu qua email; `current_user` đọc người đăng nhập từ cookie. |
| `mailer.py` | Gửi email: `LogMailer` (`MAIL_BACKEND=log`, chỉ ghi log, mặc định và dùng trong test) hoặc `SmtpMailer` (`smtp`, `smtplib` của thư viện chuẩn: Mailpit khi dev, Gmail khi demo). Gửi sau khi đã trả response (`BackgroundTasks`), lỗi gửi chỉ ghi log. |
| `emails.py` | Nội dung mail xác minh, đặt lại mật khẩu, xác nhận đã nhận góp ý (chữ trơn và HTML, chữ người dùng nhập đều được escape). |
| `conversations.py` | `/conversations`: liệt kê, đọc, đổi tên, xóa hội thoại của tài khoản; `claim_session` (quyền sở hữu), `record_turn` (ghi lịch sử). |
| `passwords.py` | Băm và kiểm mật khẩu bằng scrypt của thư viện chuẩn (không thêm dependency). |
| `deps.py` | `runtime_of`, `client_ip`, `utcnow` dùng chung giữa các router. |
| `admin.py` | `GET /admin/escalations` (lọc, phân trang, CSV), `PATCH /admin/escalations/{id}` (đánh dấu đã xử lý, mở lại), `GET /admin/corpus-status` (trạng thái dữ liệu, AD06). Mọi `/admin/*` cần tài khoản có vai trò admin. |
| `admin_users.py` | `/admin/users`: danh sách tài khoản, khóa và mở khóa (AD03). |
| `admin_documents.py` | `/admin/documents`: danh sách, chi tiết, ngừng sử dụng và dùng lại văn bản (AD04). |
| `feedback.py` | `/feedback/*`: đánh giá câu trả lời (👍/👎, lý do, ghi chú; khách cũng được, quyền theo `session_id`), góp ý chung. Rate limit riêng. |
| `admin_feedback.py` | `/admin/feedback/*`: thống kê, danh sách đánh giá (kèm câu hỏi và câu trả lời người dùng đã thấy) và góp ý, đánh dấu đã xử lý. |
| `admin_stats.py` | `GET /admin/stats?days=7|30` (số câu theo kết quả, p50/p95, đánh giá, theo ngày lịch Việt Nam, kèm kỳ trước) và `GET /admin/counts` (số đếm sidebar: câu chưa trả lời được còn mở, đánh giá xấu mới, góp ý mới). |
| `admin_queries.py` | `GET /admin/queries` (lịch sử câu hỏi: lọc ngày giờ Việt Nam, kết quả, đánh giá, chuỗi con; phân trang) và `GET /admin/queries/{id}` (chi tiết kèm câu trả lời đã lưu, đánh giá, câu chưa trả lời được liên quan). Người hỏi chỉ hiện "Khách" hoặc "Tài khoản #id", không trả email. |
| `audit.py` | `log_action` ghi nhật ký thao tác quản trị trong cùng phiên với thao tác; `GET /admin/actions` đọc nhật ký. |
| `public.py` | `/public/*`: số liệu kho, tra cứu văn bản, mục lục và nguyên văn Điều cho cổng thông tin; không cần đăng nhập, ẩn văn bản đang ngừng sử dụng. |
| `manage.py` | Lệnh trên máy cấp và thu hồi quyền admin (`make create-admin`, `revoke-admin`; admin cấp bằng lệnh coi như đã xác minh email), đặt lại mật khẩu thay người dùng khi chưa cấu hình mail (`make reset-password`, đăng xuất mọi phiên, không đổi vai trò, không mở khóa), dọn dữ liệu quá hạn lưu (`make purge-old`); không có endpoint nào nâng quyền. |
| `account.py` | `DELETE /auth/me`: người dùng tự xóa tài khoản (nhập lại mật khẩu), xóa hội thoại và checkpoint, tách số liệu khỏi người dùng, che email trong nhật ký quản trị; admin không tự xóa qua API (review #129). |
| `retention.py` | `purge_old`: dọn dữ liệu quá `RETENTION_DAYS` ngày (xóa chữ `query_logs` giữ số đo, xóa `escalations`, checkpoint và hội thoại của khách, email trong góp ý của khách); mặc định chỉ đếm (review #129). `purge_in_background`: API gọi lúc khởi động, dọn thật trong thread nền, lỗi chỉ log (review #129 ngày 21/11). |
| `schemas.py` | Hợp đồng request/response: `AskRequest`, `ResumeRequest`, `Answer`, `CitationOut`, `ErrorOut`; `answer_from_state` dựng `Answer` từ state của graph. |
| `events.py` | `step_payload`: tóm gọn phần state một node vừa ghi thành sự kiện `step` của `/stream`. |
| `runtime.py` | `Runtime`: graph dựng lười, checkpointer `PostgresSaver` trên connection pool (tách riêng để xóa hội thoại không phải nạp mô hình), engine PostgreSQL, năm rate limiter (câu hỏi mỗi tài khoản; tổng câu hỏi mỗi IP; hạn mức khách theo cookie khách; đăng ký và đăng nhập; đánh giá và góp ý), callback Langfuse. `service_error` ánh xạ lỗi hạ tầng sang 502/503/504. |
| `querylog.py` | `UsageCounter` (callback đếm lượt gọi LLM và token), `write_query_log` ghi một dòng `query_logs` kèm JSON `Answer` đã trả, trả id dòng (`Answer.answer_id`); `finish_pending_query_log` cập nhật dòng đang chờ bổ sung khi `/resume` xong; `write_failed_query_log` ghi câu chạy lỗi (mã lỗi ở `error`); `fail_pending_query_log` cho lượt bổ sung (`/resume`) chạy lỗi: cập nhật dòng đang chờ (`error`, `reply`, `awaiting=false`, cộng thời gian và token, `outcome` về NULL như mọi dòng lỗi; `clarify_question` còn nên vẫn biết câu từng hỏi lại) thay vì ghi câu bổ sung thành câu hỏi mới. |
| `ratelimit.py` | Rate limit cửa sổ cố định: Redis (dùng chung giữa các bản sao), in-memory (test, một bản sao). `Decision.remaining` là số lượt còn lại; `refund` trả một lượt (không xuống dưới 0, không đổi hạn cửa sổ). |
| `health.py` | `GET /health` (liveness, không gọi gì) và `GET /ready` (gọi nhẹ PostgreSQL, Redis, Qdrant, LLM `/models`, reranker `/health` song song, mỗi cái tối đa 3 giây). Probe thay được qua `Runtime(probes=...)` cho test. |
| `metrics.py` | `GET /metrics` cho Prometheus (deviation #24): metric HTTP của `prometheus-fastapi-instrumentator` và hai metric riêng ghi ở `chat.py` khi một lượt kết thúc: `lawrag_questions_total{kind,outcome}` (`kind` = question/resume, `outcome` thêm `error` cho lượt lỗi) và histogram `lawrag_question_seconds{kind}` (chỉ lượt chạy xong). Không có trong proxy của giao diện, chỉ Prometheus trong mạng compose đọc. |

## Endpoint

| Endpoint | Việc |
|---|---|
| `POST /invoke` | Hỏi một câu, chờ câu trả lời đầy đủ (`Answer`). |
| `POST /stream` | Như `/invoke` nhưng trả Server-Sent Events: `step` sau mỗi node, cuối cùng `result` (`Answer`) hoặc `error` (`ErrorOut`). |
| `POST /resume` | Gửi câu người dùng trả lời cho câu hỏi lại của một phiên đang dừng ở `ask_user` (HITL), chạy tiếp graph, trả `Answer`. |
| `POST /resume/stream` | Như `/resume` nhưng trả Server-Sent Events như `/stream` (review #129 B8): sau khi bổ sung, graph chạy lại cả vòng truy xuất nên giao diện hiện được từng bước, và ping 15 giây giữ kết nối qua Cloudflare Quick Tunnel (request im lặng khoảng 100 giây bị cắt, lỗi 524). Phiên không chờ bổ sung trả thẳng 409 trước khi mở luồng; không trừ hạn mức câu hỏi. Giao diện nên dùng bản này. |
| `POST /auth/register` | Tạo tài khoản bằng email, mật khẩu, tên hiển thị (tùy chọn, không trùng; để trống thì lấy phần trước @ của email, trùng thì thêm số). 201 kèm `UserOut`. Bật xác minh (`AUTH_EMAIL_VERIFICATION=true`, mặc định): gửi mail xác minh, `email_verified` là `false` và **không** đặt cookie; email đã đăng ký mà chưa xác minh thì đăng ký lại được (ghi đè). Tắt: đăng nhập luôn như trước. |
| `POST /auth/verify-email` | Thân `{"token": "…"}` lấy từ link trong mail. Ghi đã xác minh, đăng nhập luôn (đặt cookie), trả `UserOut`. Link sai, đã dùng, hết hạn (`EMAIL_VERIFY_TTL_HOURS`, mặc định 24 giờ) thì 400 `token_invalid`. |
| `POST /auth/resend-verification` | Thân `{"email": "…"}`. Gửi lại mail xác minh, link cũ hết dùng được. **Luôn 204** (email không có tài khoản, đã xác minh hay bị khóa cũng vậy) để không dò được email nào đã đăng ký. |
| `POST /auth/forgot-password` | Thân `{"email": "…"}`. Gửi link đặt lại mật khẩu (hết hạn sau `PASSWORD_RESET_TTL_MINUTES`, mặc định 30 phút) nếu có tài khoản đang hoạt động. Luôn 204 như trên. |
| `POST /auth/reset-password` | Thân `{"token": "…", "new_password": "…"}`. Đặt mật khẩu mới, đăng xuất **mọi** phiên, link một lần; tài khoản chưa xác minh được ghi là đã xác minh (bấm được link là sở hữu email). 204. |
| `POST /auth/login` | Đăng nhập, đặt cookie phiên. Đúng mật khẩu nhưng email chưa xác minh thì 403 `email_unverified`. |
| `POST /auth/logout` | Xóa phiên khỏi cơ sở dữ liệu và xóa cookie. Chưa đăng nhập cũng trả 204. |
| `GET /auth/me`, `PATCH /auth/me` | Xem hồ sơ; đổi tên hiển thị (trùng người khác thì 409 `name_taken`). |
| `DELETE /auth/me` | Tự xóa tài khoản. Thân `{"password": "…"}` (nhập lại mật khẩu; sai thì 400, quản trị viên thì 409). Xóa tài khoản, phiên đăng nhập, mọi hội thoại và checkpoint; số liệu vận hành giữ nhưng không gắn với người dùng. 204 và xóa cookie. Xem mục "Dữ liệu cá nhân". |
| `POST /auth/change-password` | Đổi mật khẩu; các phiên đăng nhập khác bị đăng xuất. 204. |
| `GET /conversations` | Hội thoại của tài khoản, mới cập nhật nhất trước. Tham số `page`, `page_size` (≤ 100). |
| `GET /conversations/{id}` | Toàn bộ lượt hỏi và trả lời của hội thoại (mỗi lượt trả lời kèm `Answer` như API đã trả). |
| `PATCH /conversations/{id}` | Đổi tên hội thoại, body `{"title": "..."}` (1–80 ký tự, gộp khoảng trắng). Không đổi thứ tự danh sách; hỏi tiếp không ghi đè tên đã đổi. Trả `ConversationSummary`. |
| `DELETE /conversations/{id}` | Xóa hội thoại: các lượt hỏi đáp, checkpoint của graph và dòng hội thoại. 204. |
| `GET /admin/escalations` | Hàng đợi leo thang, mặc định gặp gần nhất trước (`coalesce(last_seen_at, created_at)`): câu trùng vừa thất bại lại nổi lên đầu. Tham số: `reason` (`missing_document` / `retrieval_miss` / `out_of_scope`), `resolved`, `actionable=true` (chỉ `missing_document` và `retrieval_miss`, bỏ `out_of_scope`), `sort` (`last_seen` mặc định, `occurrences` gặp nhiều nhất trước, `created` ghi nhận mới nhất trước), `page`, `page_size` (≤ 200), `format=csv` (xuất mọi dòng khớp bộ lọc theo cùng thứ tự, tối đa 10.000). Mỗi dòng có `occurrences` (câu trùng được gộp), `last_seen_at`, thông tin xử lý, `query_log_id` (lượt hỏi gần nhất, do API nối sau khi ghi `query_logs` qua `link_escalation`; rỗng với câu chạy ngoài API như `run_baseline`). |
| `GET /admin/escalations/{id}` | Một dòng hàng đợi theo id (404 khi không có), để mở chi tiết dù dòng không nằm trong trang hay bộ lọc hiện tại. |
| `GET /admin/corpus-status` | Trạng thái dữ liệu (AD06): ngày snapshot, số văn bản, Điều, Khoản, số chunk và trạng thái chỉ mục Qdrant (`green`, `yellow`...; `null` khi không đọc được), mã index (`INDEX_ID`, `make api` và `make api-up` truyền vào), `llm_provider_kind`, lần nạp gần nhất, số văn bản mâu thuẫn hiệu lực, số văn bản đang ngừng sử dụng, số câu leo thang chưa xử lý, `warnings` (việc cần làm, kèm lệnh nên chạy). |
| `GET /admin/stats` | Thống kê Tổng quan: `days` = 7 hoặc 30 (khác thì 422). Trả `current` (các ngày lịch Việt Nam của kỳ, gồm hôm nay), `previous` (`days` ngày liền trước) và `by_day` (đủ `days` phần tử, ngày trống là số 0). Mỗi khoảng có số câu theo `answered`/`clarify`/`refused`/`no_basis`/`error`, `p50_ms`/`p95_ms` (nearest-rank, bỏ dòng lỗi; `null` khi không có câu) và `up`/`down` đếm theo `updated_at` của đánh giá. |
| `GET /admin/counts` | Số đếm sidebar: `unanswered_open` (chưa xử lý, lý do `missing_document`/`retrieval_miss`, không tính `out_of_scope`), `unanswered_by_reason`, `feedback_new_down`, `site_feedback_new`. |
| `GET /admin/queries` | Lịch sử câu hỏi, mới nhất trước: `date_from`/`date_to` (ngày giờ Việt Nam, gồm cả hai đầu), `outcome` (`answered`/`clarify`/`refused`/`no_basis`/`error`), `rating` (`up`/`down`), `q` (chuỗi con không phân biệt hoa thường), `page`, `page_size` (≤ 100). Câu trống `question` là câu đã dọn theo hạn lưu. |
| `GET /admin/queries/{id}` | Chi tiết một câu: số đo, `answer` (dict; `answer_unreadable=true` khi không đọc được), `feedback`, `escalation_id`/`escalation_reason` (ưu tiên `escalations.query_log_id`; dòng cũ chỉ khớp theo `question_key` khi kết quả là `no_basis`/`refused`). 404 khi không có. |
| `GET /admin/users` | Danh sách tài khoản, mới tạo nhất trước. Tham số `q` (tìm trong email, tên), `status` (`all`, `active`, `locked`), `role`, `page`, `page_size` (≤ 100). Mỗi dòng có vai trò, trạng thái khóa, lần đăng nhập gần nhất, số hội thoại. |
| `POST /admin/users/{id}/lock` | Khóa tài khoản, body tùy chọn `{"reason": "…"}`: đăng xuất khỏi mọi thiết bị, đăng nhập lại nhận 403. Không tự khóa mình, không khóa admin (400). |
| `POST /admin/users/{id}/unlock` | Mở khóa; đăng nhập lại được bằng mật khẩu cũ. |
| `GET /admin/documents` | Văn bản trong kho, ban hành mới nhất trước. Tham số `q` (số hiệu, tên), `doc_type`, `eff_effect`, `disabled`, `conflict`, `page`, `page_size` (≤ 100). |
| `GET /admin/documents/{doc_id}` | Chi tiết: hiệu lực (cả ngày suy ra), cờ mâu thuẫn, số Điều và Khoản, quan hệ hai chiều với văn bản khác (tối đa 100, có `relation_total`), link vbpl. |
| `POST /admin/documents/{doc_id}/disable` | Ngừng sử dụng, body tùy chọn `{"reason": "…"}`: từ câu hỏi kế tiếp, truy xuất bỏ mọi đoạn của văn bản này. |
| `POST /admin/documents/{doc_id}/enable` | Dùng lại văn bản đã ngừng. |
| `PATCH /admin/escalations/{id}` | `{"resolved": true, "note": "…"}` đánh dấu đã xử lý (ghi chú tối đa 1000 ký tự), `{"resolved": false}` mở lại. Ghi nhật ký thao tác. |
| `GET /admin/actions` | Nhật ký thao tác quản trị, mới nhất trước; lọc `target_type` (`user`, `document`, `escalation`), `target_id`. |
| `POST /feedback/answers` | Đánh giá câu trả lời: `{"answer_id", "session_id", "rating": "up"/"down", "reasons": [...], "comment"}`. Lý do: `wrong_info`, `wrong_citation`, `outdated`, `incomplete`, `unclear`, `other` (chỉ giữ khi `down`). Gửi lại là sửa và đưa về chưa xử lý. Không có quyền với phiên thì 404. |
| `DELETE /feedback/answers/{answer_id}?session_id=` | Bỏ đánh giá. 204. |
| `POST /feedback/site` | Góp ý chung: `{"kind": "bug"/"feature"/"missing_document"/"other", "content" (5–2000 ký tự), "email" (tùy chọn, khách)}`. 201. |
| `GET /admin/feedback/stats` | Số đánh giá 👍/👎, chưa xử lý, số lượt theo lý do; số góp ý theo loại. |
| `GET /admin/feedback/answers` | Đánh giá, mới sửa nhất trước; lọc `rating`, `reason`, `status` (`all`/`new`/`resolved`). Mỗi dòng kèm câu hỏi, `outcome`, `Answer` người dùng đã thấy, email (null nếu là khách). |
| `GET /admin/feedback/site` | Góp ý chung; lọc `kind`, `status`. |
| `PATCH /admin/feedback/answers/{id}`, `PATCH /admin/feedback/site/{id}` | `{"status": "resolved"}` hoặc `"new"` (mở lại). |
| `GET /public/stats` | Số văn bản (và còn hiệu lực), Điều, Khoản, ngày snapshot, lần nạp gần nhất. |
| `GET /public/documents`, `GET /public/document-types` | Tra cứu văn bản (`q`, `doc_type`, `eff_effect`, `page`, `page_size` ≤ 50); các loại văn bản có trong kho. |
| `GET /public/documents/{doc_id}` | Thông tin, hiệu lực, mục lục các Điều, quan hệ với văn bản khác (tối đa 100, quan hệ hướng dẫn, sửa đổi, thay thế, bãi bỏ xếp trước dẫn chiếu và căn cứ; tổng ở `relation_total`). |
| `GET /public/articles/{article_id}` | Nguyên văn một Điều (`article_id` dạng `<doc_id>:<số Điều>`), kèm `validity_events`: sự kiện hiệu lực của Điều và từng Khoản từ bảng `article_status` (phần bị tác động, ngày, văn bản tác động). `eff_effect` chỉ có khi cả Điều bị tác động. |
| `GET /health` | Liveness: `{"status": "ok"}`, không gọi dịch vụ nào. Cho healthcheck của Docker. |
| `GET /ready` | Readiness: `{"status": "ok"/"degraded"/"down", "checks": {tên: {ok, required, latency_ms, detail}}}` cho `postgres`, `redis`, `qdrant`, `llm` (mô hình `LLM_MODEL` có trong `/models`), `reranker` (`local` thì bỏ qua, `tei`/`vllm` gọi `/health`). 200 khi `ok` hoặc `degraded` (chỉ Redis lỗi: rate limit cho qua), 503 khi thiếu dịch vụ bắt buộc. Tổng thời gian tối đa 3 giây; không cần đăng nhập, không lộ địa chỉ hay khóa: `detail` của probe lỗi chỉ có tên loại lỗi (ví dụ `ConnectionError`), thông điệp đầy đủ của driver chỉ ở log. |
| `GET /metrics` | Metrics Prometheus (`metrics.py`); không vào OpenAPI, không qua proxy của giao diện. |

Tài liệu OpenAPI tự sinh ở `/docs` khi API đang chạy.

### Request

```jsonc
// POST /invoke, POST /stream
{"question": "Làm thêm giờ ngày lễ được trả bao nhiêu?", "session_id": "a1b2c3"}  // session_id tùy chọn
// POST /resume
{"session_id": "a1b2c3", "reply": "Hà Nội"}
```

`question` và `reply` dài 1–2.000 ký tự. `session_id` gồm chữ, số và `_ . : -`, tối đa 64 ký tự;
không gửi thì server tạo phiên mới và trả về trong `Answer`. Mọi câu hỏi tiếp theo của phiên gửi
cùng `session_id` để có lịch sử hội thoại. `session_id` chính là id của hội thoại trong
`/conversations`: **tạo hội thoại mới là gửi câu hỏi không kèm `session_id`**, **tiếp tục hội thoại
cũ là gửi kèm id của nó**.

```jsonc
// POST /auth/register
{"email": "quang@example.com", "password": "ít nhất 8 ký tự", "display_name": "Quang"}  // tên tùy chọn
// POST /auth/verify-email, link trong mail là <WEB_BASE_URL>/verify-email?token=…
{"token": "…"}
// POST /auth/resend-verification, POST /auth/forgot-password
{"email": "quang@example.com"}
// POST /auth/reset-password, link trong mail là <WEB_BASE_URL>/reset-password?token=…
{"token": "…", "new_password": "ít nhất 8 ký tự"}
// POST /auth/login
{"email": "quang@example.com", "password": "…"}
// PATCH /auth/me
{"display_name": "Nguyễn Văn Quang"}
// POST /auth/change-password
{"current_password": "…", "new_password": "ít nhất 8 ký tự"}
```

### `Answer`

```jsonc
{
  "session_id": "a1b2c3",
  "outcome": "answered",          // answered | clarify | refused | no_basis
  "refuse_kind": null,             // chỉ khi outcome = refused: out_of_scope | chitchat (giao diện
                                   // không gắn nhãn "Ngoài phạm vi" cho câu xã giao)
  "awaiting_reply": false,         // true: phiên đang dừng ở ask_user, gửi câu trả lời vào /resume
  "final_answer": "…",             // giữ sạch, không ghép "Căn cứ:" hay lời miễn trừ
  "clarify_question": null,        // có khi outcome = clarify
  "citations": [{
    "passage_id": "139264:98:1", "doc_id": "139264", "doc_num": "45/2019/QH14",
    "citation": "Khoản 1 Điều 98 Bộ luật Lao động 45/2019/QH14",
    "article_number": "98", "clause_number": "1",
    "quote": "…", "source_url": "https://vbpl.vn/…", "verified": true,
    "validity": "còn hiệu lực",    // nhãn hiệu lực của đoạn được trích; null khi không rõ
    "eff_effect": "in_force",      // hiệu lực văn bản: in_force, expired_partial (Điều này vẫn
                                   // áp dụng), expired_total, not_yet_in_force, suspended, obsolete
    "article_eff_effect": null,    // hiệu lực riêng của Điều/Khoản: expired_total, expired_partial,
                                   // suspended; null là theo văn bản
    "superseded": false            // văn bản đã bị văn bản khác thay thế
  }],
  "warnings": ["…"],               // giao diện hiện các lưu ý liên quan đến câu trả lời
  "related_docs": [{               // chỉ khi outcome = no_basis: văn bản liên quan trong kho để tự tra
    "doc_id": "139264", "doc_num": "45/2019/QH14", "title": "Bộ luật Lao động"
  }],                              // (câu trả lời cũ lưu dạng chuỗi đọc lại thành {"doc_num": "…"})
  "missing_docs": [{               // chỉ khi outcome = no_basis: có trên vbpl.vn nhưng kho chưa nạp
    "ref": "12/2022/NĐ-CP", "doc_num": "12/2022/NĐ-CP", "title": "…", "url": "https://vbpl.vn/…"
  }],
  "as_of": "2019-06-01",           // thời điểm áp dụng luật; null: câu hỏi không nêu ngày, áp dụng
                                   // quy định hiện hành
  "as_of_precision": "day",        // day | month | year: câu chỉ nêu "năm 2019" thì as_of là 01/01/2019
                                   // và precision là year, để giao diện ghi "năm 2019"
  "calculations": [{               // phép tính của tool calculate, để người dùng tự kiểm
    "expression": "luong_gio * 1.5", "inputs": {"luong_gio": 30000.0}, "result": "45000",
    "doc_id": "139264", "passage_id": "139264:98",
    "citation": "Điều 98 Bộ luật Lao động 45/2019/QH14"  // null khi đoạn không còn trong ngữ cảnh
  }],
  "latency_ms": 18250
}
```

Với `no_basis`, `final_answer` trả ra không còn hai đoạn `finalize` ghép cho người đọc chữ trơn
(danh sách văn bản chưa nạp, danh sách văn bản liên quan), vì đã có `missing_docs` và `related_docs`
(review #129 B1). Chỉ tầng API bỏ; state và `finalize` giữ nguyên chữ vì `run_baseline` và bước chấm
đọc state. Làm sạch ngay trong `finalize` đang chờ thống nhất với người làm Agent.

`as_of` lấy từ bước `intake`; độ chính xác tính lại ở API bằng cùng hàm regex trên câu hỏi (node
không lưu độ chính xác). Câu trả lời đã lưu trước khi có các trường này đọc lại với giá trị mặc
định (`as_of` null, `calculations` rỗng).

Hai kiểu hỏi lại, cả hai `outcome = "clarify"` và `final_answer = clarify_question`:

- `awaiting_reply = true`: hết vòng truy xuất mà ngữ cảnh vẫn mơ hồ, graph dừng ở `ask_user`. Câu
  người dùng trả lời gửi vào `POST /resume/stream` (hoặc `POST /resume` nếu không cần từng bước).
- `awaiting_reply = false`: intake thấy câu hỏi thiếu ý ngay từ đầu, graph đã kết thúc. Câu người
  dùng trả lời là một câu hỏi mới gửi vào `POST /invoke` (hoặc `/stream`) cùng `session_id`.

### Tài khoản và hội thoại

```jsonc
// UserOut: kết quả của /auth/register, /auth/login, /auth/me
{"id": 7, "email": "quang@example.com", "display_name": "Quang", "created_at": "2026-11-05T03:00:00",
 "role": "user", "email_verified": true}

// GET /conversations
{"items": [{"id": "a1b2c3", "title": "Làm thêm giờ ngày lễ được trả bao nhiêu?",
            "created_at": "…", "updated_at": "…"}], "total": 1, "page": 1, "page_size": 20}

// GET /conversations/a1b2c3
{"id": "a1b2c3", "title": "…", "created_at": "…", "updated_at": "…",
 "messages": [
   {"id": 1, "role": "user", "content": "Làm thêm giờ…", "answer": null, "created_at": "…"},
   {"id": 2, "role": "assistant", "content": "<final_answer>", "created_at": "…",
    "answer": { /* đúng như `Answer` ở trên: trích dẫn, cảnh báo, awaiting_reply... */ }}
 ]}
```

- Phiên đăng nhập nằm ở **cookie `lawrag_session`** (httpOnly, `SameSite=Lax`, sống `AUTH_TOKEN_TTL_DAYS`
  ngày); không có token nào để trình duyệt tự giữ. Đăng ký và đăng nhập đều đặt cookie này.
- Lượt trả lời cuối của hội thoại có `answer.awaiting_reply = true` thì hội thoại đang chờ người dùng
  bổ sung: gửi câu trả lời vào `/resume` cùng `session_id`. Lượt người dùng ngay sau lượt đó là câu
  bổ sung.
- Hội thoại chưa có lượt nào được trả lời (ví dụ GPU tắt ngay câu đầu) không có tên nên không hiện
  trong danh sách và `GET` trả 404.

### Sự kiện của `/stream`

Mỗi sự kiện có `event` và `data` (JSON). Server gửi `ping` mỗi 15 giây để tunnel không cắt kết nối.

| `event` | `data` |
|---|---|
| `step` | `{"node": "<tên node>", ...}`, các trường theo node: `intake` (`route_label`, `standalone_question`, `sub_questions`, `as_of`), `agent_retrieve` (`tools`: tên, tham số, số đoạn, có lấy từ cache không; `tool_call_count`), `filter_validity` (`kept`), `rerank` (`top`: 5 đoạn đầu, chỉ `passage_id`, `citation`, `score`), `grade_context` (`retrieval_eval`, `grade_skipped`, `feedback`), `expand_or_rewrite` (`missing_kind`, `retrieval_tasks`), `ask_user` (`clarifications`), `generate` (`has_basis`, `citations`), `verify_citations` (`verified`, `rejected`), `self_critique` (`grounded`, `complete`), `finalize` (`outcome`). Không gửi nguyên văn đoạn luật hay cả state. |
| `result` | `Answer`, sự kiện cuối khi chạy xong hoặc dừng hỏi lại. |
| `error` | `ErrorOut`, sự kiện cuối khi lỗi giữa chừng (mã HTTP đã gửi là 200 nên mã lỗi nằm trong `status`). |

### Lỗi

Mọi lỗi (trừ 422 kiểm tra đầu vào của FastAPI) có thân `ErrorOut`:
`{"status": 503, "detail": "…", "retry_after_s": null, "code": null}`. `code` là mã máy đọc khi cần tách lỗi cùng status: `guest_quota`, `email_unverified`, `email_taken`, `name_taken`, `token_invalid`, `mail_cooldown`.

| Mã | Khi nào |
|---|---|
| 400 | `/auth/change-password`: mật khẩu hiện tại sai, hoặc mật khẩu mới trùng mật khẩu cũ. `/auth/verify-email`, `/auth/reset-password`: link sai, đã dùng hoặc hết hạn (`token_invalid`). |
| 400 | Quản trị: tự khóa mình, khóa tài khoản admin. |
| 401 | Sai email hoặc mật khẩu (cùng một thông báo cho cả hai); cần đăng nhập (`/auth/me`, `/conversations`, `/admin/*`). |
| 403 | Đăng nhập đúng mật khẩu nhưng tài khoản đã bị khóa, hoặc email chưa xác minh (`email_unverified`); tài khoản thường gọi `/admin/*` ("cần quyền quản trị"). |
| 404 | Hội thoại không tồn tại hoặc **không thuộc người đang gọi** (không phân biệt hai trường hợp, để không lộ id nào có thật); quản trị: tài khoản hoặc văn bản không có. |
| 409 | `/resume` cho phiên không đang chờ câu trả lời; `/auth/register` với email đã đăng ký (`email_taken`) hoặc tên hiển thị đã có người dùng (`name_taken`, so không phân biệt hoa thường và khoảng trắng thừa); `PATCH /auth/me` đổi sang tên đã có người dùng. |
| 422 | Request sai dạng (câu hỏi rỗng, `session_id` có ký tự lạ, `reason` lạ, email sai dạng, mật khẩu ngắn hơn 8 ký tự). |
| 429 | Vượt rate limit (câu hỏi, hoặc đăng ký / đăng nhập); header `Retry-After` và `retry_after_s` là số giây phải chờ. Khách hết hạn mức thì `code` là `guest_quota` và `detail` mời đăng nhập (giao diện hiện khác câu "thao tác quá nhanh"). |
| 502 | LLM trả lỗi HTTP (ví dụ sai `LLM_MODEL`). |
| 503 | Không gọi được LLM (GPU tắt), reranker, Qdrant hoặc PostgreSQL; chưa dựng được graph. |
| 504 | LLM quá `LLM_TIMEOUT_S`. |

## Quyết định phải giữ

- **Không bật CORS.** Trình duyệt chỉ gọi route proxy cùng origin của app Next.js (`web/app/api`),
  proxy chuyển cookie phiên `lawrag_session` lên API. Không origin nào được gọi thẳng API từ trình
  duyệt, nên không cần `allow_credentials` hay danh sách method (review #129 B7). Muốn mở cho client
  khác thì phải cấu hình CORS đầy đủ (credentials, đủ method, header `Cookie`) kèm test.

- **Khởi động được khi GPU tắt.** Import `main` không mở kết nối nào; graph (mô hình embedding,
  Qdrant, checkpointer) dựng lười ở request đầu. Lỗi lúc dựng trả 503 kèm lý do, request sau dựng
  lại. Endpoint LLM đọc từ `.env` qua `config.py`.
- **Checkpointer là `PostgresSaver`** trên PostgreSQL sẵn có, không dùng `SqliteSaver`
  (deviation #20): HITL `interrupt()` cần checkpoint bền giữa hai request. Mỗi phiên một `thread_id`
  (= `session_id`).
- **HITL bật mặc định** (`HITL_ENABLED=true`); chạy đánh giá thì tắt (`make agent-dev` tự tắt).
- **API stateless** (#22): tiến trình không giữ gì của phiên, chạy được nhiều bản sao. Redis chỉ
  giữ bộ đếm rate limit; Redis lỗi thì cho qua và log cảnh báo.
- **Rate limit có hai bộ đếm:** `RATE_LIMIT_QUESTIONS` (mặc định 10) mỗi tài khoản, và
  `RATE_LIMIT_PER_IP` (mặc định 60) là tổng mọi câu hỏi từ một IP, của khách lẫn tài khoản, rộng hơn
  vì cả phòng cùng wifi hay sau proxy chung một IP công khai (review #132 B6). Tài khoản phải qua cả
  hai; khách qua bộ đếm theo IP và hạn mức khách (mục dưới). `/resume` không trừ hạn mức: nó chỉ chạy khi phiên đang dừng chờ bổ sung, lượt hỏi gây ra lần
  dừng đã được tính. Không đếm theo
  `session_id`: id do người gọi tự gửi, mỗi câu một id ngẫu nhiên là mỗi câu một bộ đếm mới, không
  bao giờ bị chặn.
- **Hạn mức khách** (#159, chốt 27/11): khách hỏi tối đa `GUEST_QUOTA_QUESTIONS` câu (mặc định 5)
  mỗi `GUEST_QUOTA_WINDOW_S` giây (mặc định 86400) để khuyến khích đăng nhập. Đếm theo cookie
  khách `lawrag_guest` (backend tự cấp: `secrets.token_urlsafe`, httpOnly, `SameSite=Lax`, Secure
  theo `AUTH_COOKIE_SECURE`; thiếu hay sai dạng thì cấp mới), không theo IP (cả phòng bảo vệ chung
  wifi) hay `session_id` (khách tự gửi). Xóa cookie là né được: chấp nhận, đây chỉ là lời nhắc mềm,
  trần IP vẫn chống lạm dụng. Cửa sổ cố định như các bộ đếm khác: hết lượt thì chờ tới 07:00 sáng
  hôm sau (giờ Việt Nam). Hết lượt trả 429 `code="guest_quota"` và không trừ thêm vào bộ đếm IP;
  bị trần IP chặn thì hoàn lượt khách vừa trừ. `/invoke`, `/stream` của khách trả header
  `X-Guest-Quota-Remaining`. Không tính: `/resume`; câu ngay sau một lượt `clarify` không dừng chờ
  trong cùng phiên (câu làm rõ; mỗi lần hỏi lại miễn một câu, đọc dòng `query_logs` gần nhất của
  phiên); lượt lỗi (exception, 5xx, sự kiện `error` của `/stream`) được hoàn bằng `refund`. Phiên
  khách không gắn với cookie, nên ai biết `session_id` cũng hưởng được lượt miễn đó: chấp nhận, vì
  muốn được miễn thì phải nhận về một câu hỏi lại. `refused`, `no_basis` tính như câu thường. Đo
  tải phải tắt (`GUEST_QUOTA_QUESTIONS=0`, đã đặt trong `docker-compose.loadtest.yml`).
- Sau Cloudflare Tunnel, IP kết nối là của `cloudflared`, nên đặt
  `API_TRUST_PROXY_HEADERS=true` để đọc `CF-Connecting-IP`; chỉ bật khi API không mở cổng ra mạng
  (`make api` nghe ở `127.0.0.1`), không thì ai cũng giả được IP. Chạy local không bật cờ này thì
  mọi người dùng qua giao diện đều mang IP của proxy Next (`127.0.0.1`), nên mọi giới hạn theo IP
  (câu hỏi của khách, đăng ký, đăng nhập) là giới hạn chung của cả hệ thống.
- **Câu hỏi lỗi của tài khoản vẫn vào lịch sử.** LLM tắt hay lỗi giữa chừng thì vẫn ghi lượt hỏi
  (không có lượt trả lời) và đặt tên hội thoại, để người dùng thấy lại câu đã hỏi và hỏi lại trong
  cùng hội thoại; giao diện tự tạo `session_id` cho hội thoại mới nên hỏi lại được dù lượt lỗi không
  trả id về. `/resume` bị từ chối 409 (phiên không chờ) thì không ghi. Câu hỏi hay câu bổ sung chỉ
  gồm khoảng trắng bị 422, không chạy Agent.
- **Khách vẫn hỏi được, chỉ có tài khoản mới có lịch sử.** Không có cookie đăng nhập thì `/invoke`,
  `/stream`, `/resume` chạy như trước và không ghi `messages`. Người đăng nhập có hội thoại gắn với
  tài khoản (`sessions.user_id`).
- **Quyền sở hữu hội thoại.** Hội thoại của tài khoản chỉ chủ dùng được; người khác, kể cả khách, gửi
  `session_id` đó đều nhận 404. Ngược lại người đăng nhập cũng không nhận phiên của khách. Vì vậy
  **đăng nhập hay đăng xuất thì giao diện phải bắt đầu hội thoại mới** (bỏ `session_id` cũ).
  Người đăng nhập chỉ mở hội thoại mới (`/invoke`, `/stream`) bằng id **chưa có checkpoint**: id đã
  có checkpoint mà chưa có dòng `sessions` là phiên dở của khách (phiên khách đang chờ hỏi lại chưa
  có dòng) hoặc thread của lượt `make agent-dev`, nhận vào thì kế thừa lịch sử hội thoại của người
  khác. `/resume` của người đăng nhập chỉ chạy trên hội thoại đã có dòng của chính mình. Khách thì
  không bị kiểm hai điều này: id của khách là bí mật của người cầm nó (như trước khi có tài khoản).
- **Phiên đăng nhập là cookie httpOnly + token lưu băm trong cơ sở dữ liệu**, không dùng JWT:
  JavaScript trên trang không đọc được token (lỗi XSS không lấy cắp được phiên) và đăng xuất hủy phiên
  ngay vì xóa dòng `auth_tokens`. Đăng nhập lại hay đăng ký tài khoản khác trên cùng trình duyệt thì
  token đang nằm trong cookie bị thu hồi luôn, không nằm lại trong DB tới khi hết hạn. Cookie `SameSite=Lax` và mọi endpoint đổi dữ liệu nhận JSON nên
  trang khác không gửi được request cùng cookie (CSRF). Đặt `AUTH_COOKIE_SECURE=true` khi vào bằng
  HTTPS (Cloudflare Tunnel). Giao diện gọi qua route proxy cùng origin, nên proxy phải chuyển `Cookie`
  lên backend và `Set-Cookie` về trình duyệt.
- **Mật khẩu băm bằng scrypt** (N=2^15, r=8, p=3, theo OWASP), chuẩn hóa NFKC trước khi băm; chuỗi lưu
  mang tham số của chính nó. Đăng nhập sai email hay sai mật khẩu trả cùng thông báo và tốn thời gian
  như nhau. Đăng ký và đăng nhập có rate limit riêng theo IP (và theo email khi đăng ký, đăng nhập). Đăng ký
  trùng email trả 409, tức là lộ email đã đăng ký, đánh đổi để người dùng biết vì sao không đăng ký được.
- **Chưa có:** đổi email.
- **Lịch sử hội thoại lưu ở `messages`, không lấy từ checkpoint**, vì checkpoint chỉ giữ 12 lượt chữ
  của `final_answer`, không có trích dẫn hay cảnh báo. Mỗi lượt trả lời lưu JSON `Answer` đúng như API
  đã trả. Ghi lịch sử lỗi chỉ log cảnh báo, không làm mất câu trả lời.
- **Xóa hội thoại** xóa `messages`, checkpoint của graph và dòng `sessions`. `query_logs` và
  `escalations` **giữ lại** làm số liệu vận hành (mục 4.6) và dữ liệu phân tích lỗi, nhưng `query_logs`
  bị tách khỏi hội thoại (`session_id` về NULL) nên không còn lần ngược ra tài khoản; hai bảng này vẫn
  chứa chữ của câu hỏi.
- **Mọi câu hỏi đều có một dòng `query_logs`** (review #129 B2, B3), để đếm được số câu phải hỏi
  lại, số người bỏ đi giữa chừng và tỷ lệ lỗi:
  - Câu chạy xong: `outcome` là một trong bốn loại kết quả.
  - Câu dừng ở `ask_user` (HITL): ghi ngay khi dừng với `outcome="clarify"`, `awaiting=true` và
    `clarify_question` là câu hệ thống hỏi. `/resume` chạy xong thì **cập nhật chính dòng đó**
    (`outcome` cuối, `awaiting=false`, `reply` là câu người dùng bổ sung; hỏi lại lần nữa thì
    `reply` nối thêm và dòng vẫn chờ). `latency_ms` và token cộng dồn các lượt; `iterations` và
    `tool_calls` đọc từ state nên đã tính cả các lượt. Người dùng bỏ đi, gửi câu khác vào cùng phiên
    thì dòng cũ còn `awaiting=true`, đếm được là câu bỏ dở.
  - Câu chạy lỗi (LLM tắt, quá thời gian, Qdrant hay PostgreSQL tắt, lỗi code): `outcome` để trống,
    không thêm loại kết quả thứ năm; `error` là `llm_down`, `llm_timeout`, `llm_error`, `qdrant_down`,
    `db_down`, `dependency_down` hoặc `internal`, kèm `latency_ms` và token đã tốn. Áp cho `/invoke`,
    `/stream` và `/resume`. Mã lỗi dò cả lỗi gốc bọc trong `ServiceError`.
  - `trace_id` chưa điền. Câu không trả lời được thì node `record_escalation` ghi `escalations`.
  - Dòng khách không có `user_id` được tạo cùng lúc ghi nhật ký (kể cả câu dừng hỏi lại), nên tài khoản
    đăng nhập sau không giành được phiên của khách đó.
- **Quản trị viên là tài khoản có vai trò `admin`** (AD01, AD02), không còn mật khẩu chung
  `ADMIN_PASSWORD`: đăng nhập và đăng xuất bằng chính `/auth/login`, `/auth/logout` (cookie phiên),
  `/auth/me` trả `role` để giao diện hiện lối vào trang quản trị. Quyền admin **chỉ cấp bằng lệnh trên
  máy** (`make create-admin EMAIL=…`, thu hồi bằng `python -m lawrag.api.manage revoke-admin`), không
  có endpoint nào nâng quyền, nên ai có link demo cũng không tự thành admin được. Biết được admin nào
  khóa tài khoản nào (`users.locked_by`), ngừng văn bản nào (`disabled_documents.disabled_by`).
- **Khóa tài khoản** (AD03) xóa ngay mọi phiên của nó; đăng nhập lại nhận 403 **sau khi** kiểm mật
  khẩu (không có mật khẩu thì không dò được tài khoản nào đang bị khóa). Không khóa được chính mình
  hay admin khác, để không ai khóa được hết quản trị viên qua giao diện.
- **Văn bản chỉ lấy từ vbpl.vn qua pipeline** (AD04): không có chỗ sửa chữ của luật, vì mọi bảng kho
  tri thức được dựng lại từ `data/raw` ở mỗi lần `make load-db`. "Ngừng sử dụng" ghi vào bảng vận hành
  `disabled_documents` (pipeline không đụng, không khóa ngoại tới `documents` để lần nạp lại không
  làm mất quyết định); node `filter_validity` của graph đọc bảng này ở mỗi câu hỏi và bỏ mọi đoạn của
  văn bản đó, kèm cảnh báo "bỏ qua văn bản đang ngừng sử dụng", nên có tác dụng ngay mà không cần
  đánh chỉ mục lại. Lượt `make agent-dev` cũng chịu ảnh hưởng này. **"Thêm" và "cập nhật" văn bản**
  (lấy lại từ vbpl.vn rồi nạp) thuộc AD05, **chưa làm**: phần đánh chỉ mục chưa thay được từng văn
  bản, cần thống nhất với người làm pipeline trước.
- CSV xuất ra vô hiệu hóa ô bắt đầu bằng `= + - @` vì câu hỏi do người dùng gõ.
- **`final_answer` giữ sạch**, không ghép "Căn cứ:" hay disclaimer; giao diện tự render
  `citations`, `warnings`.
- **Mật khẩu băm bằng scrypt, không dùng SHA-256** (review nhóm trưởng 06/12 hỏi băm SHA-256).
  SHA-256 thiết kế để chạy nhanh: lộ bảng `users` thì máy thường thử được hàng tỷ mật khẩu mỗi giây.
  scrypt cố ý chậm (khoảng 0,2 giây mỗi lần) và tốn bộ nhớ, có muối ngẫu nhiên riêng từng tài khoản
  nên hai người cùng mật khẩu ra hai bản băm khác nhau. SHA-256 chỉ dùng cho token ngẫu nhiên 256 bit
  (cookie phiên, link trong mail), loại không thể dò.
- **Xác minh email và quên mật khẩu** (review nhóm trưởng 06/12): link một lần lưu bản băm trong
  `email_tokens`; cấp link mới cùng loại thì link cũ hết dùng được; gửi lại mail xác minh và quên
  mật khẩu luôn trả 204 để không dò được email đã đăng ký; đặt lại mật khẩu đăng xuất mọi phiên. Mail
  gửi sau khi trả response, máy chủ mail lỗi không làm hỏng đăng ký. Tài khoản có trước khi bật xác
  minh và admin cấp bằng lệnh được coi như đã xác minh. Khách điền email trong góp ý **không** nhận
  mail xác nhận: địa chỉ chưa xác minh, gửi tới đó thì form góp ý thành chỗ bắn mail tới địa chỉ bất
  kỳ. Đổi email chưa làm (cần gửi link xác minh tới email mới).
- **Giãn cách giữa hai mail** (`EMAIL_RESEND_COOLDOWN_S`, mặc định 60 giây, tính riêng mail xác minh và
  mail đặt lại mật khẩu): gửi lại sớm hơn vẫn trả 204 nhưng không gửi thêm, link trong mail trước vẫn
  dùng được; đăng ký lại sớm hơn thì 429 kèm `retry_after_s`. Nút gửi lại trên giao diện đếm ngược
  cùng số giây.
- **Chưa xác minh chỉ là đăng ký tạm** (`auth.is_pending`): vẫn là dòng trong `users` để giữ chỗ email
  và tên, nhưng đăng ký lại cùng email thì ghi đè tên, mật khẩu và link. Quá 24 giờ mà không còn link
  dùng được thì bị xóa, mỗi lần có người đăng ký và lúc API khởi động. Trang quản trị không liệt kê.
  Tài khoản bị khóa, từng đăng nhập hay admin không bao giờ bị ghi đè hay xóa theo đường này. Giới
  hạn: người khác đăng ký bằng email của bạn rồi bạn bấm link trong mail đó thì tài khoản mang mật
  khẩu của họ; mail dặn bỏ qua nếu không tự đăng ký, và "Quên mật khẩu" lấy lại được.
- **Tên hiển thị không trùng**, so theo `users.display_name_key` (NFC, gộp khoảng trắng, `casefold`,
  model tự tính mỗi lần gán tên) có ràng buộc unique: "Đức Anh", "đức  anh" là một tên. Đăng ký không
  nhập tên thì lấy phần trước @ của email, đã có người dùng thì thêm 2, 3...

### Tài khoản lưu gì trong cơ sở dữ liệu

| Bảng | Cột | Ghi chú |
|---|---|---|
| `users` | `email` | chữ thường, unique |
| | `password_hash` | `scrypt$N$r$p$muối$băm` (base64), không lưu mật khẩu gốc ở đâu cả |
| | `display_name`, `display_name_key` | tên hiện ra; khóa so trùng (unique) |
| | `email_verified_at` | trống là chưa bấm link xác minh |
| | `role`, `is_active`, `locked_*`, `last_login_at`, `created_at` | vai trò, khóa tài khoản, lần đăng nhập gần nhất |
| `auth_tokens` | `token_hash`, `expires_at` | SHA-256 của token trong cookie phiên (14 ngày); đăng xuất là xóa dòng |
| `email_tokens` | `purpose` (`verify`, `reset`), `token_hash`, `expires_at`, `used_at` | SHA-256 của token trong link mail; dùng một lần |

## Dữ liệu cá nhân

Người hỏi về lao động hay kể chuyện riêng (tên công ty, mức lương, vụ việc). Luật Bảo vệ dữ liệu cá
nhân 91/2025/QH15 (hiệu lực 01/01/2026) cho người dùng quyền biết, đồng ý và rút lại. Bảng dưới là
**nguồn câu chữ** cho giao diện (trang Giới thiệu, form đăng ký, ô hỏi): sửa hành vi ở đây thì sửa
chữ ở đó. `RETENTION_DAYS` (mặc định 90) là thời hạn lưu chữ của câu hỏi.

| Dữ liệu | Ở đâu | Giữ bao lâu | Xóa thế nào |
|---|---|---|---|
| Email, tên hiển thị, mật khẩu (băm), thời điểm xác minh email, phiên đăng nhập, link một lần trong mail | `users`, `auth_tokens`, `email_tokens` | Đến khi người dùng xóa tài khoản; đăng ký không xác minh thì xóa sau 24 giờ; link trong mail hết hạn sau 24 giờ (xác minh) hoặc 30 phút (đặt lại mật khẩu) và bị dọn khi cấp link mới | `DELETE /auth/me` (nhập lại mật khẩu) |
| Mail gửi đi (xác minh, đặt lại mật khẩu, xác nhận góp ý) | Không lưu trong cơ sở dữ liệu; nhà cung cấp SMTP (Gmail khi demo) thấy người nhận và nội dung | Theo nhà cung cấp mail | Không gửi mail tới email khách tự điền trong góp ý (chưa xác minh) |
| Lịch sử hội thoại của tài khoản | `sessions`, `messages`, checkpoint | Đến khi người dùng xóa hội thoại hoặc tài khoản | `DELETE /conversations/{id}`; xóa tài khoản thì xóa hết |
| Câu hỏi và câu trả lời, **cả của khách** | `query_logs` (chữ: câu hỏi, câu hỏi lại, câu bổ sung, câu trả lời) | `RETENTION_DAYS` ngày | `make purge-old` xóa chữ, **giữ số đo** (kết quả, lỗi, độ trễ, token, ngày) để làm số liệu vận hành |
| Câu không trả lời được | `escalations` | `RETENTION_DAYS` ngày (tính từ lần gặp gần nhất) | `make purge-old` xóa dòng |
| Hội thoại của khách và hội thoại dở | checkpoint, `sessions` | `RETENTION_DAYS` ngày | `make purge-old` |
| Nhận xét về câu trả lời, góp ý chung | `answer_feedback`, `site_feedback` | Nội dung giữ làm số liệu, không gắn với người dùng sau khi xóa tài khoản | Xóa tài khoản bỏ `user_id` và email; email của khách bị xóa sau `RETENTION_DAYS` ngày |
| Nhật ký quản trị | `admin_actions` | Giữ | Dòng nhắc tới tài khoản đã xóa bị che email và lý do |
| Hội thoại đang mở của khách (giao diện, #160) | `sessionStorage` của trình duyệt (khóa `lawrag.guestChat`), không gửi đi đâu thêm | Tới khi đóng tab | Bấm "Cuộc trò chuyện mới", đăng nhập hoặc đăng xuất thì xóa; phiên khách không chuyển vào tài khoản khi đăng nhập sau |
| Cookie khách `lawrag_guest` | Trình duyệt của khách; bộ đếm `g:<id>` ở Redis | `GUEST_QUOTA_WINDOW_S` (mặc định 24 giờ) | Hết hạn tự mất; chỉ là id ngẫu nhiên để đếm lượt hỏi, không gắn với câu hỏi, không ghi vào `query_logs` |
| Câu hỏi gửi sang Langfuse Cloud | Dịch vụ bên thứ ba, máy chủ ở nước ngoài | Theo Langfuse (gói Hobby 30 ngày) | Chỉ khi `.env` có khóa Langfuse; không có khóa thì không gửi |

Hệ quả cần nói đúng với người dùng:

- Khách **không** có lịch sử hội thoại trong ứng dụng, nhưng câu hỏi của khách **vẫn được lưu** ở
  `query_logs`, `escalations` và checkpoint tới hết hạn lưu.
- Xóa hội thoại xóa lịch sử và checkpoint của tài khoản; câu hỏi còn ở `query_logs` (không gắn với
  tài khoản) tới hết hạn lưu.
- Xóa tài khoản xóa mọi hội thoại, phiên đăng nhập và thông tin tài khoản; quản trị viên không tự
  xóa qua API (thu hồi quyền bằng `python -m lawrag.api.manage revoke-admin` trước).
- API tự dọn dữ liệu quá hạn mỗi lần khởi động (chạy nền, không chặn khởi động; PostgreSQL chưa lên
  thì chỉ log cảnh báo). API chạy liền nhiều ngày thì dữ liệu vừa quá hạn nằm tới lần khởi động sau,
  hoặc dọn tay bằng `make purge-old ARGS=--apply` (không có `--apply` thì chỉ đếm).
- API tự cập nhật nhãn hiệu lực cấp văn bản theo ngày thật lúc khởi động và 00:01 giờ Việt Nam mỗi ngày
  (`processing/validity_roll.py`, deviation #94; thread nền, lỗi chỉ log). Tắt bằng
  `VALIDITY_ROLL_ENABLED=false` khi API chạy chung kho cố định dùng để đo.

## Cách chạy

Cần `make up` (PostgreSQL, Qdrant, Redis), kho đã nạp (`make load-db`, index Qdrant) và vLLM ở
`LLM_BASE_URL` khi muốn hỏi thật. Thiếu các dịch vụ này API vẫn lên, request trả 503.

```bash
make api                         # uvicorn ở 127.0.0.1:8090
make api ARGS="--reload"         # tự nạp lại khi sửa code
make api API_PORT=8095
# dạng đầy đủ
.venv/bin/python -m uvicorn lawrag.api.main:app --host 127.0.0.1 --port 8090
```

Request đầu tiên chậm (nạp BGE-M3 và reranker trên CPU, dựng checkpointer). Thử nhanh:

```bash
curl -s localhost:8090/invoke -H 'Content-Type: application/json' \
  -d '{"question": "Làm thêm giờ vào ngày lễ được trả lương thế nào?"}'
curl -N localhost:8090/stream -H 'Content-Type: application/json' \
  -d '{"question": "Làm thêm giờ vào ngày lễ được trả lương thế nào?"}'
make create-admin EMAIL=quang@example.com     # một lần: cấp quyền admin (hỏi mật khẩu nếu tạo mới)
make reset-password EMAIL=thu@example.com    # người dùng quên mật khẩu: đặt mật khẩu mới (hỏi)
curl -s -c admin.txt localhost:8090/auth/login -H 'Content-Type: application/json' \
  -d '{"email": "quang@example.com", "password": "…"}'
curl -s -b admin.txt localhost:8090/admin/corpus-status
```

Tài khoản và hội thoại cần bảng mới: chạy `make migrate` (migration `a3f1c6d92b47`) trước khi dùng.
Đăng ký rồi gọi tiếp bằng cùng một cookie (`curl -c cookies.txt` lưu, `-b cookies.txt` gửi lại):

```bash
curl -s -c cookies.txt localhost:8090/auth/register -H 'Content-Type: application/json' \
  -d '{"email": "quang@example.com", "password": "mat-khau-dai-123"}'
curl -s -b cookies.txt -c cookies.txt localhost:8090/invoke -H 'Content-Type: application/json' \
  -d '{"question": "Làm thêm giờ vào ngày lễ được trả lương thế nào?"}'
curl -s -b cookies.txt localhost:8090/conversations
```

Tài khoản admin và bảng `disabled_documents` cần migration `b7d2e5f1a9c3`: chạy `make migrate`.

Biến `.env` riêng của API: `REDIS_URL`,
`RATE_LIMIT_QUESTIONS`, `RATE_LIMIT_PER_IP`, `RATE_LIMIT_WINDOW_S`, `API_TRUST_PROXY_HEADERS`, `AUTH_COOKIE_NAME`,
`AUTH_TOKEN_TTL_DAYS`, `AUTH_COOKIE_SECURE`, `AUTH_RATE_LIMIT_ATTEMPTS`, `AUTH_RATE_LIMIT_WINDOW_S`,
`RETENTION_DAYS` (xem `.env.example`).

## Test

Test offline trong `tests/api/`: `TestClient`, graph agentic thật với LLM viết sẵn và retriever giả
của `tests/agent/`, SQLite trong bộ nhớ, rate limiter in-memory. Không cần GPU, Docker hay Redis.
Test tài khoản và hội thoại (`test_auth.py`, `test_conversations.py`) dùng một client cho mỗi "trình
duyệt" (`another_client`) để thử quyền sở hữu giữa hai người dùng và khách; scrypt được hạ tham số
trong test (`tests/api/conftest.py`), tham số thật có test riêng.

```bash
make test
.venv/bin/pytest tests/api
```
