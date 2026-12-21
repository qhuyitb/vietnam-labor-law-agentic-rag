"""Cấu hình tập trung. Mọi module đọc cấu hình ở đây, không đọc thẳng os.environ."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Toàn bộ cấu hình lúc chạy, nạp từ biến môi trường và file .env (nếu có)."""

    # `.env.override` (nếu có) đọc sau và thắng `.env`: `make demo-fallback` ghi endpoint LLM dự phòng
    # vào đó, `make demo-primary` xóa đi để quay về vLLM tự host (deviation #23)
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.override"), env_file_encoding="utf-8", extra="ignore"
    )

    # LLM (API tương thích OpenAI). Mọi khâu dùng vLLM tự host; provider chỉ dự phòng ngày demo.
    llm_base_url: str = "http://localhost:8000/v1"
    llm_model: str = "Qwen/Qwen3-14B-AWQ"
    llm_api_key: str = "EMPTY"
    # "anthropic": chỉ cho thí nghiệm so mô hình ngoài số báo cáo (deviation #70), đề cương cấm API
    # thương mại; khóa đọc từ ANTHROPIC_API_KEY, không dùng LLM_API_KEY
    llm_provider_kind: Literal["vllm", "openrouter", "anthropic"] = "vllm"
    anthropic_api_key: str = ""
    llm_temperature: float = 0.1
    llm_max_tokens: int = 2048
    llm_seed: int | None = 42
    llm_timeout_s: int = 120
    # Thinking mode của Qwen3 cho mọi node (chỉ để thí nghiệm, mặc định tắt; ghi vào kết quả đo)
    llm_thinking: bool = False
    # Thinking chỉ ở `agent_retrieve`, nơi mô hình chọn tỷ lệ và dựng biểu thức cho `calculate`
    # (deviation #60 hướng (b)); `intake` và các node ép JSON giữ tắt. Trần token riêng vì khối
    # <think> dài, dùng trần chung 2048 thì lời gọi tool bị cắt.
    agent_retrieve_thinking: bool = False
    llm_thinking_max_tokens: int = 4096

    # Judge chấm câu trả lời (deviation #79). Từ 14/12 mặc định là Qwen3-32B-AWQ tự host bằng vLLM
    # (Modal hoặc Vast, chỉ đổi JUDGE_BASE_URL); "jev" giữ để chạy lại kết quả TypeSafe Jev cũ.
    judge_backend: Literal["qwen", "jev"] = "qwen"
    judge_base_url: str = "http://localhost:8001/v1"
    judge_model: str = "Qwen/Qwen3-32B-AWQ"
    judge_api_key: str = "EMPTY"
    # Phán quyết cứng nên temperature 0; seed của lần hỏi thứ i là judge_seed + i
    judge_temperature: float = 0.0
    judge_seed: int = 42
    judge_max_tokens: int = 4096
    judge_timeout_s: float = 300.0
    # Backend "jev": TypeSafe Jev qua API, chỉ để chấm điểm. `typesafe_api_key` rỗng thì lệnh chấm
    # báo lỗi rõ; ghim phiên bản vì alias `jev-latest` đổi.
    typesafe_api_key: str = ""
    jev_base_url: str = "https://api.typesafe.ai/v1"
    jev_model: str = "jev-1.14.0"
    jev_timeout_s: float = 60.0
    # Câu có xác suất lưng chừng (0,3-0,7) được hỏi lại ngần này lần rồi lấy trung bình
    jev_uncertain_repeats: int = 3
    # Ngân sách ký tự của các đoạn ngữ cảnh trong một state gửi judge. Qwen judge: 40k ký tự tiếng
    # Việt khoảng 16k token, cộng câu hỏi và đầu ra vẫn dưới --max-model-len 32768 của
    # deploy/modal_judge.py; Jev giới hạn 64k token/request.
    judge_context_chars: int = 40000

    # Embedding và reranker (mặc định chạy CPU)
    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    embedding_device: Literal["cpu", "cuda"] = "cpu"
    # Số token tối đa khi embedding. FlagEmbedding mặc định cắt ở 512, làm 18,5% chunk mất phần
    # cuối mà không báo; BGE-M3 nhận tới 8192, chunk dài nhất của kho khoảng 3.000 token.
    embedding_max_length: int = Field(default=8192, ge=16, le=8192)
    # Reranker chạy ở đâu: "local" là sentence-transformers trong tiến trình (mặc định), "tei" gọi
    # service Text Embeddings Inference, dành cho GPU (deviation #30); "vllm" gọi /rerank của một tiến
    # trình vLLM chạy cùng card với LLM. Chỉ bật "tei" hoặc "vllm" sau make rerank-check.
    reranker_backend: Literal["local", "tei", "vllm"] = "local"
    reranker_url: str = "http://localhost:8081"

    # Nơi lưu trữ. QDRANT_URL=":memory:" chạy Qdrant trong tiến trình, cho máy không có Docker.
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "labor_law"
    # Thời gian chờ mỗi request tới Qdrant (giây). Mặc định của qdrant-client chỉ vài giây, không đủ
    # khi máy GPU thuê ghi về Qdrant máy cá nhân qua SSH tunnel trên mạng yếu (lần index 2026-10-22).
    qdrant_timeout_s: int = 60
    # Tag index đang nạp trong Qdrant (`INDEX_ID` của Makefile, ví dụ "2026-10-01-v9"). Chỉ để ghi vào
    # `config` của kết quả chạy; `make baseline-dev` / `make agent-dev` truyền giá trị này vào.
    index_id: str = ""

    # Truy xuất. Ba số này chỉ được tinh chỉnh trên tập dev (TODO GĐ 3). top_k 10 chọn ở lượt
    # `make eval-tune` 2026-10-14 (docs/notes/retrieval-results.md, deviation #35); rrf_k không có tác dụng.
    retrieval_top_k: int = Field(default=10, ge=1, description="mỗi nhánh lấy bao nhiêu trước RRF")
    rrf_k: int = Field(default=60, ge=1)
    rerank_keep: int = Field(
        default=8, ge=1, le=20, description="giữ lại bao nhiêu chunk sau rerank"
    )
    # "+psycopg" chọn driver psycopg 3 (đã có trong dependencies); thiếu nó SQLAlchemy đi tìm psycopg2.
    postgres_dsn: str = "postgresql+psycopg://lawrag:lawrag@localhost:5432/lawrag"

    # Giám sát
    langfuse_host: str = "https://cloud.langfuse.com"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    # Ngân sách gọi tool: ba mức giới hạn lồng nhau (đề cương mục 3.3)
    max_tool_calls_per_run: int = Field(default=4, ge=1)
    max_iterations: int = Field(default=3, ge=1)
    max_tool_calls_total: int = Field(default=12, ge=1)
    # Dừng sớm một lần chạy ReAct sau ngần này lượt tool liền không đem về đoạn mới; 0 là tắt
    # (deviation #55, buổi đo 25/10: Agent dò quanh `get_document_status` tới hết ngân sách)
    max_unproductive_calls: int = Field(default=2, ge=0)
    # Số lượt tối đa của mỗi tool tra hiệu lực/quan hệ (`get_document_status`,
    # `get_related_documents`) trong một lần chạy ReAct; hai tool này không tính vào luật dừng sớm.
    # 0 là không giới hạn (deviation #58, buổi đo 26/10: q3-18, q3-22 dừng trước khi gọi get_document)
    max_metadata_calls_per_run: int = Field(default=2, ge=0)
    # Ngân sách token cho phần ngữ cảnh trong prompt của node generate. vLLM chạy context 16k;
    # 10k để chừa chỗ cho system prompt, câu hỏi và max_tokens của câu trả lời.
    generate_context_budget_tokens: int = Field(default=10_000, ge=1_000)
    # Trần token cho một đoạn trong prompt của generate: đoạn dài hơn bị cắt (kèm dấu báo), để một
    # đoạn cả Mục hay Chương không chiếm hết ngân sách ngữ cảnh (buổi đo 07/11, q2-22).
    generate_passage_max_tokens: int = Field(default=4_000, ge=200)
    hitl_enabled: bool = True
    # Áp danh sách văn bản quản trị viên đã ngừng sử dụng (bảng `disabled_documents`) ở node
    # `filter_validity`. Bật cho API; `run_baseline` tắt mặc định để một cú bấm trên trang quản trị
    # không lặng lẽ đổi số đo (giống `hitl_enabled`, review #132 B5).
    disabled_docs_enabled: bool = True
    # Nhãn hiệu lực cấp văn bản tự cập nhật theo ngày thật (processing/validity_roll.py, deviation #94):
    # API roll lúc khởi động và mỗi ngày 00:01 giờ VN. Đặt false khi đo trên kho cố định mà API
    # chạy chung kho đó, để nhãn của snapshot không bị đổi giữa các lượt đo.
    validity_roll_enabled: bool = True

    # Cấu hình ablation của graph agent (deviation #62), đổi qua env, không sửa code giữa các lượt:
    # 5a tắt CRAG (bỏ grade_context và expand_or_rewrite, một vòng truy xuất rồi sinh); 5b tắt
    # Self-RAG (bỏ self_critique); 5c tắt multi-hop (gỡ get_related_documents khỏi tool, không
    # tách câu con); 6 gỡ tool calculate (đo trên nhóm 5). Bỏ Adaptive RAG: intake vẫn viết câu
    # độc lập và `as_of` nhưng bỏ route (mọi câu đi truy xuất, không từ chối hay hỏi lại) và không
    # tách câu con; tool `get_related_documents` vẫn giữ (thay 5c trong bảng ablation, deviation #62).
    adaptive_enabled: bool = True
    crag_enabled: bool = True
    self_critique_enabled: bool = True
    multihop_enabled: bool = True
    calculate_enabled: bool = True
    # Bảng trường hợp cho câu tính toán (deviation #78): generate cho mô hình chép quy tắc thành bảng
    # (điều kiện, công thức, quote) và trích dữ kiện; code chọn trường hợp, tính và kiểm. Mặc định tắt,
    # đo như một biến thể riêng. Tắt `calculate_enabled` (cấu hình 6) thì bảng cũng tắt.
    calc_table_enabled: bool = False
    calc_table_retries: int = Field(default=1, ge=0)
    calc_table_context_budget_tokens: int = Field(default=6_000, ge=1_000)
    # Thẻ công thức viết sẵn (deviation #90): Điều trong ngữ cảnh có thẻ thì bước bảng dùng bảng của
    # thẻ, mô hình chỉ chọn thẻ và trích dữ kiện; không có thẻ hay thẻ không đạt thì về bảng mô hình
    # tự chép. Mặc định tắt để cấu hình cũ giữ nguyên số đo 22/11. Cần `calc_table_enabled`.
    formula_cards_enabled: bool = False
    formula_cards_dir: str = "data/formula_cards"
    # grade_context chỉ gọi LLM khi điểm rerank cao nhất nằm ở vùng xám (đề cương node 7). Điểm
    # là sigmoid của cross-encoder, trong (0, 1). Số ban đầu lấy từ lượt bản cơ sở 22/10 (24/43 câu
    # dev ≥ 0,95; câu nhóm 4 cao nhất 0,913), chỉnh lại ở buổi GPU.
    grade_skip_high: float = Field(default=0.95, ge=0.0, le=1.0)
    grade_skip_low: float = Field(default=0.05, ge=0.0, le=1.0)

    # API (src/lawrag/api). Không có CORS: trình duyệt chỉ gọi qua proxy cùng origin của web/.
    # Redis giữ bộ đếm rate limit dùng chung giữa các bản sao API (#22); để trống thì đếm trong tiến
    # trình, chỉ đúng khi chạy một bản sao
    redis_url: str = "redis://localhost:6379/0"
    # Cache ứng viên truy xuất và embedding câu hỏi giữa các câu hỏi (retrieval/cache.py, #22): Redis
    # khi có REDIS_URL, không thì trong tiến trình. Mặc định tắt; bật cho API khi demo, luôn tắt khi
    # đánh giá để số đo không phụ thuộc thứ tự câu. Không bao giờ cache câu trả lời.
    cache_enabled: bool = False
    cache_ttl_s: int = 3600
    # Số câu hỏi (/invoke, /stream) mỗi tài khoản trong một cửa sổ; 0 là tắt. /resume (câu bổ sung
    # khi hệ thống hỏi lại) không tính: nó chỉ chạy được khi phiên đang dừng chờ, lượt đó đã tính
    rate_limit_questions: int = Field(default=10, ge=0)
    rate_limit_window_s: int = Field(default=60, ge=1)
    # Tổng số câu hỏi từ một IP (khách và tài khoản cộng lại), cùng cửa sổ, hạn mức rộng hơn: sau
    # Cloudflare hay trong cùng một wifi (buổi bảo vệ) cả phòng chung một IP công khai (review #132
    # B6); 0 là tắt
    rate_limit_per_ip: int = Field(default=60, ge=0)
    # Hạn mức riêng của khách (chưa đăng nhập), để khuyến khích đăng nhập (#159, chốt 27/11): đếm
    # theo cookie khách `guest_cookie_name` (id ngẫu nhiên do backend cấp), không theo IP (cả phòng
    # bảo vệ chung wifi) hay `session_id` (khách tự gửi). Cửa sổ cố định như các bộ đếm khác: 86400
    # giây là hết lượt thì chờ tới 07:00 sáng hôm sau (giờ Việt Nam). 0 là tắt; đo tải phải tắt
    guest_quota_questions: int = Field(default=5, ge=0)
    guest_quota_window_s: int = Field(default=86400, ge=1)
    guest_cookie_name: str = "lawrag_guest"
    # Thời hạn lưu chữ của câu hỏi và câu trả lời trong `query_logs`, `escalations`, checkpoint của
    # khách (review #129 vòng 2). `make purge-old` dọn các dòng quá hạn; số đo vận hành thì giữ
    retention_days: int = Field(default=90, ge=1)
    # Đăng nhập: cookie httpOnly giữ token phiên, bảng `auth_tokens` giữ bản băm của token
    auth_cookie_name: str = "lawrag_session"
    auth_token_ttl_days: int = Field(default=14, ge=1)
    # Thuộc tính Secure của cookie: bật khi người dùng vào bằng HTTPS (Cloudflare Tunnel). Để tắt khi
    # chạy http://localhost, vì cookie Secure không gửi lại qua HTTP trên một số trình duyệt
    auth_cookie_secure: bool = False
    # Số lần đăng ký / đăng nhập mỗi IP (và mỗi email khi đăng nhập) trong một cửa sổ, chống dò mật
    # khẩu; 0 là tắt
    auth_rate_limit_attempts: int = Field(default=10, ge=0)
    auth_rate_limit_window_s: int = Field(default=300, ge=1)
    # Đăng ký phải bấm link xác minh gửi qua email rồi mới đăng nhập được. Tắt (false) thì đăng ký
    # xong đăng nhập luôn như trước, dùng khi đo tải hay chạy thử không có máy gửi mail
    auth_email_verification: bool = True
    # Hạn của link xác minh email (giờ) và link đặt lại mật khẩu (phút)
    email_verify_ttl_hours: int = Field(default=24, ge=1)
    # Mỗi tài khoản nhận tối đa một mail xác minh (và một mail đặt lại mật khẩu) trong chừng này giây;
    # 0 là tắt. Giao diện đếm ngược cùng số này (RESEND_COOLDOWN_S ở web/app/components/AuthEmailForms.tsx)
    email_resend_cooldown_s: int = Field(default=60, ge=0)
    password_reset_ttl_minutes: int = Field(default=30, ge=5)
    # Gửi email: `log` chỉ ghi nội dung mail vào log (mặc định, không cần máy chủ mail; dev copy link
    # từ log), `smtp` gửi thật qua SMTP. Dev dùng Mailpit (`make mail-up`, SMTP cổng 1025, xem mail ở
    # http://localhost:8025), demo dùng Gmail SMTP với app password (smtp.gmail.com:587, STARTTLS)
    mail_backend: Literal["log", "smtp"] = "log"
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_user: str = ""
    smtp_password: str = ""
    # `starttls` (cổng 587, Gmail), `ssl` (cổng 465) hoặc `none` (Mailpit)
    smtp_security: Literal["none", "starttls", "ssl"] = "none"
    smtp_timeout_s: int = Field(default=15, ge=1)
    # Địa chỉ người gửi hiện trong mail; với Gmail phải trùng tài khoản đăng nhập SMTP
    mail_from: str = "Hỏi đáp pháp luật lao động <no-reply@lawrag.local>"
    # Địa chỉ trang web mà link trong mail trỏ về (trang /verify-email, /reset-password)
    web_base_url: str = "http://localhost:3000"
    # Số lần gửi đánh giá câu trả lời và góp ý mỗi IP (hoặc tài khoản) trong một cửa sổ, chống spam;
    # 0 là tắt
    feedback_rate_limit_attempts: int = Field(default=30, ge=0)
    feedback_rate_limit_window_s: int = Field(default=600, ge=1)
    # Đọc IP người dùng từ CF-Connecting-IP / X-Forwarded-For. Chỉ bật khi API chỉ nhận request qua
    # Cloudflare Tunnel; bật khi API mở thẳng ra mạng thì ai cũng giả được IP để né rate limit
    api_trust_proxy_headers: bool = False

    # Kho dữ liệu
    # Ngày snapshot: ngày tải (ghi vào manifest, metadata chunk) và mốc "hôm nay" khi process/knowledge
    # suy hiệu lực. Để trống (hoặc không đặt) thì là hôm nay theo giờ Việt Nam, như DAG Airflow; đặt
    # một ngày cụ thể để khóa kho, ví dụ SNAPSHOT_DATE=2026-10-01 khi dựng lại kho của lượt đo cũ.
    snapshot_date: str = Field(default="", validate_default=True)
    domain: str = "labor"
    data_dir: Path = Path("data")
    # Lọc phạm vi kho lúc đọc (processing/scope.py, deviation #14)
    scope_max_depth: int = Field(default=2, ge=0)

    # Gateway của vbpl.vn (xem docs/notes/vbpl-survey.md)
    gateway_base_url: str = "https://vbpl-bientap-gateway.moj.gov.vn/api"
    gateway_min_interval_s: float = 0.3
    gateway_timeout_s: int = 30
    gateway_max_retries: int = 3
    # Giới hạn riêng cho check_source để một lượt tra cứu không giữ Agent quá lâu.
    check_source_timeout_s: int = Field(default=10, ge=1)
    check_source_max_retries: int = Field(default=2, ge=1)
    check_source_max_pages: int = Field(default=5, ge=1)

    @field_validator("snapshot_date")
    @classmethod
    def _snapshot_today_when_empty(cls, value: str) -> str:
        """Trống thì lấy ngày hôm nay theo giờ Việt Nam (UTC+7), dạng YYYY-MM-DD."""
        value = value.strip()
        return value or datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def document_list_path(self) -> Path:
        return self.data_dir / "testset" / "document_list.csv"

    @property
    def excluded_ids_path(self) -> Path:
        return self.data_dir / "testset" / "excluded_ids.txt"


@lru_cache
def get_settings() -> Settings:
    """Trả về đối tượng cấu hình dùng chung cho cả tiến trình."""
    return Settings()
