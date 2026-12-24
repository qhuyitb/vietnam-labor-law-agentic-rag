# `web` — giao diện Next.js

Trả lời câu hỏi: **người dùng thấy gì?** App Next.js (React) thay Streamlit (deviation #65), GĐ 5
trong `TODO.md`, issue #119. App chỉ gọi backend FastAPI (`src/lawrag/api`, issue #118), không tự
gọi LLM, truy xuất hay cơ sở dữ liệu. Đặt ở `web/` ngoài `src/lawrag` vì là app Node riêng, có
`package.json`, test và image Docker của nó.

## Các trang

URL công khai bằng tiếng Anh như code (`/chat`, `/documents`, `/about`, `/feedback`; #158), chữ trên
trang vẫn tiếng Việt. Link cũ (`/hoi-dap`, `/van-ban/...`, `/gioi-thieu`, `/gop-y`) chuyển hướng
vĩnh viễn sang đường mới, giữ query string (`redirects()` trong `next.config.ts`); trang văn bản
đọc `?article=N`, vẫn nhận `?dieu=N` của link cũ.

- **Trang chủ (`/`).** Ô hỏi nhanh (gửi sang `/chat?q=`, khung chat tự gửi một lần rồi xóa
  `?q`), bản xem trước một câu trả lời, số liệu kho, sáu chủ đề thường gặp (bấm là hỏi câu mẫu),
  văn bản mới ban hành, phạm vi và giới hạn. Viết cho người dùng; phần kỹ thuật ở `/about`. Các trang trừ khung chat và các trang đăng nhập, đăng ký, quên và đặt lại mật khẩu, xác minh email có header và footer chung (`app/(public)/(site)/layout.tsx`).
- **Chatbot ở góc màn hình (#160).** Mọi trang có header và footer (trừ `/login`, `/register`) có nút
  tròn mascot ở góc phải dưới; khoảng 3 giây sau khi vào trang nút lắc và chào một lần mỗi phiên trình
  duyệt (trang chủ không chào). Bấm mở cửa sổ chat nhỏ (nạp lười, màn dưới 640px thành sheet toàn
  màn hình): chip câu hỏi mẫu, một dòng trạng thái theo bước thay cho danh sách bước, câu trả lời kèm
  chip trích dẫn dẫn sang `/documents/<id>?article=N`, nút Hữu ích / Chưa tốt. "Mở rộng" sang `/chat`
  (tài khoản: `/chat?c=<session_id>`; khách: hội thoại chuyển qua `sessionStorage`). Ở trang văn bản có
  chip "Hỏi về văn bản này" điền sẵn câu hỏi. Có câu trả lời mới khi cửa sổ đóng thì nút hiện chấm đỏ.
- **Hội thoại của khách và hạn mức (#159, #160).** Hội thoại đang mở của khách giữ trong
  `sessionStorage` (khóa `lawrag.guestChat`, không dùng `localStorage`), dùng chung giữa cửa sổ nhỏ và
  `/chat`: reload hay chuyển trang không mất, đóng tab là mất; xóa khi bấm "Cuộc trò chuyện mới",
  đăng nhập hoặc đăng xuất. Còn từ 2 câu miễn phí trở xuống thì hiện "Còn N/5 câu hôm nay"; hết lượt
  (429 `guest_quota`) thì ô nhập thành thẻ Đăng nhập / Đăng ký. `/login?next=` đưa người dùng về đúng
  trang sau khi đăng nhập (chỉ nhận đường dẫn trong trang công khai, `lib/nav.ts`).
- **Hỏi đáp (`/chat`).** Gọi `/stream`, đọc Server-Sent Events và hiện từng bước của Agent (phân tích
  câu hỏi, tool đã gọi kèm tham số, lọc hiệu lực, chấm ngữ cảnh, sinh, kiểm trích dẫn, tự đánh giá).
  Bốn outcome hiển thị khác nhau; `no_basis` liệt kê văn bản liên quan kèm cảnh báo. Trích dẫn hiện
  số hiệu, Điều/Khoản, đoạn nguyên văn, link vbpl.vn, nhãn hiệu lực (tô màu theo
  `eff_effect`/`article_eff_effect`) và `verified`; `warnings` hiện riêng. Luôn có dòng cảnh báo
  câu trả lời không thay thế tư vấn của luật sư.
- **Bố cục.** Header chung ở trên như mọi trang (điều hướng, sáng/tối, tài khoản; review #133), dưới
  là ba cột: thanh bên trái nền trung tính (nút tạo hội thoại mới và lịch sử), khung chat giữa (tiêu
  đề hội thoại, nút ẩn/hiện panel căn cứ), panel Căn cứ pháp lý bên phải. Màn hình hẹp: thanh bên
  trượt ra bằng nút ☰, panel nổi đè lên khung chat.
- **Lịch sử hội thoại (US08).** Thanh bên gom hội thoại theo Hôm nay / 7 ngày trước / Cũ hơn; mỗi mục
  sửa tên tại chỗ (`PATCH /conversations/{id}`) và xóa được; mở lại một hội thoại hiện lại các lượt,
  kể cả trạng thái đang chờ bổ sung. Khách vẫn hỏi được nhưng không lưu; thanh bên nhắc đăng nhập.
- **Câu trả lời và căn cứ (US06, US07).** Câu trả lời đọc Markdown giới hạn (đoạn, gạch đầu dòng, danh
  sách số, chữ đậm) bằng `lib/markdown.ts`, dựng phần tử React chứ không chèn HTML. Chỗ nhắc "Điều N" /
  "Khoản K Điều N" khớp một trích dẫn giữ nguyên chữ, thêm số chỉ mục `[n]` nhỏ bấm được (review #133:
  danh sách nguồn chỉ hiện đầy đủ ở panel). Dòng meta trên câu trả lời: thời điểm áp dụng luật (`Answer.as_of`
  kèm độ chính xác: câu hỏi chỉ nêu năm thì ghi "năm 2019", không ghi 01/01/2019; câu trả lời từ backend
  cũ không có trường này thì lấy từ bước `intake`, mở lại từ lịch sử thì không hiện) và "x/y trích dẫn
  đã kiểm" (bấm mở panel); phép tính của tool `calculate` (công thức, đầu vào, kết quả, Điều chứa công
  thức). Khi không có căn cứ (`no_basis`): văn bản liên quan trong kho dẫn sang `/documents/{doc_id}`, văn
  bản chưa nạp dẫn ra vbpl.vn kèm nhãn "chưa có trong kho" (review #133 W5); nhãn kết quả chỉ hiện với `no_basis`, `refused`, `clarify`; thời gian xử lý nằm ở
  "Các bước xử lý". Panel: mỗi thẻ có số `[n]`, đoạn nguyên văn, hiệu lực, link vbpl.vn; trích dẫn chưa
  kiểm xếp sau, mờ hơn, kèm lời giải thích.
- **Đánh giá câu trả lời.** Dưới mỗi câu trả lời đã xong có nút Hữu ích / Chưa tốt (icon nét;
  `POST /feedback/answers`, mã là `Answer.answer_id`). Chưa tốt mở form chọn lý do và ghi chú; bấm lại nút đang chọn là bỏ đánh
  giá. Khách cũng đánh giá được. Mở lại hội thoại cũ thì đánh giá đã gửi hiện lại.
- **Cổng thông tin.** `/` (trang chủ): ô hỏi nhanh, chủ đề thường gặp, kho văn bản (`/public/stats`),
  phạm vi và giới hạn. `/about` (Giới thiệu hệ thống, cho người muốn biết hệ thống làm việc ra
  sao và để trình bày trước hội đồng): các bước hệ thống trả lời, bốn loại kết quả, kho dữ liệu, dữ
  liệu của người dùng được lưu thế nào (review #133). `/feedback`: form
  góp ý chung (`/feedback/site`) và câu hỏi thường gặp. `/documents`: tra cứu (`/public/documents`),
  cột lọc loại văn bản và hiệu lực; `/documents/[docId]?article=98`: thẻ thông tin, mục lục Điều theo
  Chương (bấm để đọc nguyên văn: bỏ dòng tiêu đề Điều lặp, mỗi Khoản và Điểm một dòng; trên nguyên văn là hiệu lực
  riêng của Điều và từng Khoản từ `validity_events`: phần bị tác động, ngày, văn bản tác động, ghi rõ khi
  suy từ văn bản sửa đổi; review #133 W8), văn bản liên
  quan theo nhóm (hướng dẫn, sửa đổi bổ sung, thay thế, bãi bỏ lên đầu; căn cứ ban hành, dẫn chiếu
  và văn bản ngoài kho thu gọn; `lib/relations.ts`), nút hỏi về văn bản. Thẻ trích dẫn trong panel
  Căn cứ link tới đúng Điều.
- **Mất phiên và máy chủ treo.** Proxy chờ backend tối đa 30 giây (trừ `/invoke`, `/stream`,
  `/resume`, `/resume/stream`) rồi trả 504; trình duyệt chờ 35 giây. API cần đăng nhập trả 401 (phiên hết hạn, đổi
  mật khẩu ở máy khác, bị khóa) thì giao diện về trạng thái khách. Đang đăng nhập mà mở `/login`,
  `/register` thì trang báo tài khoản hiện tại và nút đăng xuất để đổi tài khoản.
- **HITL.** Kết quả có `awaiting_reply: true` (graph dừng ở `ask_user`) thì ô nhập chuyển sang "Gửi
  bổ sung" và tin nhắn tiếp theo gọi `/resume/stream` (SSE như `/stream`: lượt bổ sung chạy lại cả vòng
  truy xuất nên cũng hiện từng bước, review #133 W12). Hỏi lại kiểu `awaiting_reply: false` (intake thấy câu
  thiếu ý) thì tin nhắn tiếp theo là câu hỏi mới cùng `session_id`.
- **Tài khoản (US01–US04).** `/register`, `/login` có link "← Quay lại Hỏi đáp" ở đầu khung. Mọi ô
  mật khẩu có nút con mắt ẩn/hiện (`Field.tsx`); lỗi hiện ngay dưới đúng ô: email sai dạng (kiểm khi
  rời ô, cùng quy tắc với backend, `lib/validation.ts`), mật khẩu dưới 8 ký tự, hai ô chưa khớp, trùng
  mật khẩu cũ, sai email hoặc mật khẩu (dưới ô mật khẩu), trùng tên hay trùng email (mã `name_taken`,
  `email_taken` từ backend). Trên mọi trang, kể cả hỏi đáp, bấm avatar ở góc phải header mở menu:
  Thông tin cá nhân (sang trang `/profile`, không còn cửa sổ nổi), Trang quản trị (admin), Đăng xuất.
  **`/profile`** (`AccountPage.tsx`) có cột trái (thẻ tóm tắt: avatar, tên hiển thị, email kèm nhãn đã
  xác minh, vai trò; menu dọc; link quay lại Hỏi đáp) và cột phải hiện một mục, mục đang mở nằm trên
  địa chỉ (`?muc=mat-khau`, `?muc=xoa-tai-khoan`) để tải lại trang vẫn đúng chỗ; ở trang này nút tài
  khoản trên header sáng như mục đang xem. Thông tin cơ bản: sửa tên hiển thị (nút "Lưu thay đổi" chỉ
  sáng khi tên đổi), email chỉ đọc. Đổi mật khẩu xong hiện banner ở đầu trang. Mục **Xóa tài khoản**
  (`DELETE /auth/me`) trong khung viền đỏ: nhập lại mật khẩu và tích xác nhận; quản trị viên chỉ thấy
  hướng dẫn thu hồi quyền admin trước (backend không cho admin tự xóa qua API). Rời trang hỏi đáp để
  sang `/profile` thì câu đang trả lời dở bị dừng; hội thoại đã lưu mở lại được từ lịch sử. Form đăng
  ký có đoạn thông báo xử lý dữ liệu rút gọn (chi tiết ở trang Giới thiệu) và ô "Tôi đã đọc và đồng ý"
  (chưa tích thì nút bị khóa, dòng nhắc nằm dưới nút); màn "Kiểm tra hộp thư" có link đăng ký lại với
  email khác; ô hỏi nhắc không nhập thông tin định danh; trang Giới thiệu mục
  "Dữ liệu của bạn" nêu đúng lưu gì, bao lâu, xóa thế nào. Mọi câu chữ này ở `lib/privacy.ts`, khớp
  mục "Dữ liệu cá nhân" của `src/lawrag/api/README.md` (review #133). Phiên nằm trong cookie httpOnly do backend
  đặt; giao diện hỏi `/auth/me` khi mở trang để biết ai đang đăng nhập.
- **Quản trị (`/admin`, AD01–AD04, AD06).** Khu riêng, không nằm trên thanh điều hướng công khai
  (quản trị viên vào bằng mục "Trang quản trị" trong menu tài khoản hoặc gõ `/admin`). Root layout riêng
  `app/(admin)/layout.tsx`, trang đăng nhập riêng `/admin/login` (chưa đăng nhập thì chuyển sang đó kèm
  `?next=`, chỉ nhận đường trong `/admin`). Chỉ tài khoản vai trò `admin` (cấp bằng `make create-admin`)
  vào được; quyền thật do backend kiểm. Sidebar trái (thu thành cột icon dưới 1280px, ngăn kéo dưới
  768px), mỗi mục một URL, bộ lọc, trang và mục đang mở chi tiết nằm trên URL (tải lại, Back, gửi link
  đều giữ). Bảng thành thẻ trên điện thoại; chi tiết mở ở khung trượt phải; mọi thao tác ghi lý do qua
  hộp thoại (khóa tài khoản, ngừng văn bản bắt buộc lý do).
  - *Tổng quan:* dải số liệu so với kỳ trước (câu hỏi, trả lời được, không có căn cứ, hữu ích, p95,
    câu chưa trả lời được), biểu đồ kết quả theo ngày (bấm cột sang mục Câu hỏi của ngày đó), thời gian
    trả lời p50/p95, đánh giá theo ngày, câu chưa trả lời được theo lý do, khối "Cần xử lý", dải dịch
    vụ. Chọn 7 hoặc 30 ngày (`?days=`), ngày tính theo giờ Việt Nam.
  - *Câu hỏi:* lịch sử lượt hỏi (`query_logs`), lọc ngày, kết quả, đánh giá, tìm chữ; chi tiết gồm câu
    trả lời và trích dẫn người dùng đã thấy, số vòng, tool, LLM, token, đánh giá. Người hỏi chỉ hiện
    "Khách" / "Tài khoản #id".
  - *Câu chưa trả lời được* (bảng `escalations`, "hàng đợi leo thang" trong đề cương): mặc định chỉ
    thiếu văn bản và truy xuất trượt, ngoài phạm vi là lựa chọn riêng; chi tiết có ngữ cảnh đã tìm,
    chuỗi tool, link câu hỏi gốc; đánh dấu đã xử lý với ghi chú mẫu theo lý do, xử lý hàng loạt, mở
    lại, xuất CSV.
  - *Đánh giá & góp ý:* tỉ lệ Hữu ích / Chưa tốt, lý do Chưa tốt, danh sách đánh giá (link sang chi
    tiết câu hỏi) và góp ý chung, đánh dấu đã xử lý.
  - *Văn bản:* tìm, lọc hiệu lực, tình trạng sử dụng, mâu thuẫn; ngừng dùng / dùng lại chỉ trong khung chi tiết.
  - *Người dùng:* tìm, lọc trạng thái và vai trò, khóa (bắt buộc lý do) và mở khóa; không khóa được
    chính mình hay quản trị viên khác.
  - *Nhật ký:* mọi thao tác quản trị, lọc theo loại đối tượng.
  - *Hệ thống:* dịch vụ (`GET /ready`, nhãn LLM theo `llm_provider_kind`) và kho dữ liệu, mã chỉ mục.

## Module

| Đường dẫn | Việc |
|---|---|
| `app/(public)/layout.tsx`, `app/(admin)/layout.tsx`, `app/components/DocumentHead.tsx`, `AuthProvider.tsx`, `SiteHeader.tsx` | Hai root layout (trang công khai nạp `globals.css`, khu quản trị nạp `admin.css`; chuyển giữa hai khu là tải lại trang), phần `<head>` chung, người đang đăng nhập (`/auth/me`), header công khai. `app/global-not-found.tsx` là trang 404 chung (cờ `experimental.globalNotFound`). |
| `app/(public)/chat/page.tsx`, `app/components/Home.tsx`, `chat/ChatApp.tsx` | Trang hỏi đáp: phiên (`session_id`), gửi câu hỏi qua `/stream`, câu bổ sung qua `/resume/stream`, nút dừng. `ChatApp` dựng lại khi đổi người dùng. |
| `app/(public)/(auth)/` | Đăng nhập, đăng ký, quên và đặt lại mật khẩu, xác minh email: bố cục chia đôi `AuthSplit` (form trái, panel nền navy có lưới như hero trang chủ bên phải, màn < 900px ẩn panel), không có header và footer của site. |
| `app/(public)/(site)/` | Nhóm trang có header chung (hồ sơ, giới thiệu, tra cứu văn bản, góp ý); trang hỏi đáp `/chat` nằm ngoài nhóm (có header chung nhưng không có footer, khung chat chiếm phần còn lại của màn hình). |
| `app/components/portal/` | `HomePage`, `FeedbackPage`, `SiteFeedbackForm`, `DocumentSearch`, `DocumentView`; `SiteHeader`, `SiteFooter` ở `app/components/`. |
| `app/components/chat/` | `useChat` (hook hội thoại dùng chung cho `/chat` và cửa sổ nhỏ: gửi qua `/stream`, bổ sung qua `/resume/stream`, dừng, nạp lại, số lượt khách, giữ hội thoại khách trong `sessionStorage`), `GuestQuota` (dòng số lượt còn lại, thẻ hết lượt), `FeedbackBar` (Hữu ích / Chưa tốt), `Sidebar` (tạo mới, lịch sử, sửa tên, xóa), `CitationPanel`, `Composer` (ô nhập tự giãn; `compact` cho cửa sổ nhỏ), `icons` (SVG viết tay, avatar). |
| `app/components/widget/` | Chatbot ở góc màn hình (#160): `WidgetProvider` (context trong layout `(site)`: mở/đóng, hội thoại, câu đang gõ, chấm đỏ, văn bản đang xem), `ChatLauncher` (nút tròn, lắc, bong bóng chào, ẩn ở `/login`, `/register`), `ChatWidget` (cửa sổ chat nhỏ, nạp lười bằng `next/dynamic`), `Mascot` (SVG con robot), `widget.module.css`. Hiệu ứng mở/đóng dùng `motion`. |
| `app/login`, `app/register`, `app/components/AuthForms.tsx` | Đăng nhập, đăng ký; các form của trang tài khoản (tên hiển thị, đổi mật khẩu, xóa tài khoản). |
| `app/profile`, `app/components/AccountPage.tsx` | Trang tài khoản hai cột thay cho cửa sổ nổi cũ: thẻ tóm tắt, menu dọc, một mục mỗi lần (`?muc=`). |
| `app/components/Field.tsx`, `lib/validation.ts` | Ô mật khẩu có nút ẩn/hiện, dòng lỗi dưới ô; kiểm tra email, độ dài và khớp mật khẩu (cùng quy tắc backend). |
| `app/verify-email`, `app/forgot-password`, `app/reset-password`, `app/components/AuthEmailForms.tsx` | Luồng qua email: màn "kiểm tra hộp thư" sau đăng ký và nút gửi lại mail xác minh (cũng hiện ở trang đăng nhập khi backend trả 403 `email_unverified`), trang mở link xác minh (gửi token một lần rồi hiện thẻ kích hoạt thành công, có nút vào `/chat`), quên mật khẩu, đặt mật khẩu mới từ link trong mail. |
| `app/components/SubmitButton.tsx` | Nút gửi form dùng chung (góp ý, đăng nhập, đăng ký, hồ sơ): sẵn sàng, đang gửi (vòng xoay, `aria-busy`), khóa (viền liền, nền tối mờ, chữ xám, con trỏ not-allowed; dòng nói còn thiếu gì nằm dưới nút). Sẵn sàng là màu nhấn xanh ngọc; `danger` đỏ đặc. |
| `app/components/StepList.tsx`, `AnswerView.tsx` | Các bước của Agent; câu trả lời theo outcome, thẻ trích dẫn (không hiện `warnings`, chỉ ghi ở API). |
| `app/(admin)/admin/`, `app/components/admin/` | Khu quản trị: `(panel)/<mục>/page.tsx` trong khung `AdminShell` (sidebar, chặn theo vai trò, số đếm), `login/` ngoài khung; mỗi mục một component (`AdminOverview`, `Questions`, `Unanswered`, `Feedback`, `Documents`, `Users`, `AdminLog`, `System`), `Dialog`, `Drawer`, `charts/DayCharts`, khối dựng chung `ui.tsx`. Hook `useLoad` (`app/components/`) tải theo bộ lọc, bỏ phản hồi cũ về muộn. |
| `components/ui/`, `hooks/`, `components.json`, `lib/utils.ts` | Component shadcn/ui sinh bằng `npx shadcn@latest add <tên>` (Base UI, style nova). Giữ bản sinh ra, chỉ sửa token hoặc chữ tiếng Việt; `sonner.tsx` đọc sáng/tối từ `data-theme` thay `next-themes`. ESLint bỏ qua hai thư mục này. |
| `lib/adminQuery.ts`, `lib/chart.ts` | Bộ lọc trên URL (`readFilters`/`writeFilters`, `safeAdminNext`) và số liệu cho Tổng quan (`pct`, `delta`, `pointDelta`, `formatMs`). |
| `app/api/[...path]/route.ts` | Proxy cùng origin tới backend (`API_URL`), chuyển nguyên stream SSE. |
| `proxy.ts`, `lib/documents.ts` | Kiểm mã văn bản với backend trước khi vẽ `/documents/<mã>`: mã không có thì chuyển sang trang tĩnh `/documents/not-found` (`notFound()`) để nhận HTTP 404; backend tắt hay chậm thì cho qua (review #133). |
| `lib/proxy.ts` | Danh sách endpoint được chuyển tiếp, URL đích, header đi qua (gồm IP người dùng cho rate limit). |
| `lib/api.ts` | Hàm gọi API phía trình duyệt (hỏi đáp, tài khoản, hội thoại, quản trị), xử lý sự kiện SSE, câu báo lỗi theo mã HTTP. |
| `lib/markdown.ts`, `lib/history.ts` | Markdown giới hạn và gắn thẻ trích dẫn; nhóm lịch sử theo thời gian. |
| `lib/conversation.ts` | Chuyển tin nhắn đã lưu của một hội thoại thành các lượt hiển thị; hội thoại có đang chờ bổ sung không. |
| `lib/sse.ts` | Bộ đọc SSE theo từng mẩu (đúng cả khi `\r\n` bị cắt giữa hai mẩu). |
| `lib/steps.ts`, `lib/labels.ts`, `lib/format.ts` | Diễn giải sự kiện `step`, nhãn tiếng Việt, màu hiệu lực, định dạng ngày giờ. |
| `lib/nav.ts`, `lib/guestChat.ts`, `lib/topics.ts` | `safeNext` kiểm `?next=` của `/login`; đọc/ghi hội thoại khách trong `sessionStorage`; sáu chủ đề và câu hỏi mẫu dùng ở trang chủ và cửa sổ chat. |
| `lib/privacy.ts` | Câu chữ về dữ liệu cá nhân dùng chung cho trang Giới thiệu, form đăng ký, ô hỏi, thanh bên (hạn lưu `RETENTION_DAYS` = 90 ngày như backend). |
| `lib/relations.ts` | Nhóm và xếp văn bản liên quan theo loại quan hệ; tách nguyên văn một Điều thành Khoản, Điểm. |
| `lib/types.ts` | Kiểu dữ liệu khớp schema của backend (`src/lawrag/api/README.md`). |

## Quyết định phải giữ

- **Trình duyệt chỉ gọi `/api/...` cùng origin; route proxy chuyển tới `API_URL`.** `API_URL` đọc
  lúc chạy (không có tiền tố `NEXT_PUBLIC_`, không bị đóng vào bundle lúc build), nên một image dùng
  được cho mọi nơi đặt backend. Demo chỉ mở **một** Cloudflare Quick Tunnel cho giao diện; URL
  tunnel đổi mỗi lần chạy cũng không phải build lại; backend vẫn chỉ nghe ở `127.0.0.1`.
- **Proxy chỉ mở các endpoint giao diện dùng** (danh sách `ROUTES` trong `lib/proxy.ts`: hỏi đáp,
  `/auth/*`, `/conversations*`, `/admin/*` với đúng method); `/docs`, `/openapi.json`, đường khác hay
  method khác trả 404. Đoạn `.`/`..` bị chặn, từng đoạn đường dẫn được mã hóa. Chỉ POST, PATCH và
  DELETE có thân (`forwardsBody`): `DELETE /auth/me` kèm mật khẩu, còn các DELETE khác không gửi thân.
- **Phiên đăng nhập là cookie httpOnly của backend.** Proxy chuyển header `Cookie` lên backend và giữ
  từng `Set-Cookie` trả về; JavaScript không đọc được token. Không chuyển `Authorization`.
- **Chặn quyền ở giao diện chỉ để hiển thị.** Ẩn mục Quản trị và tắt nút khóa quản trị viên không thay
  cho kiểm quyền: mọi API `/admin` do backend kiểm (`require_admin`).
- **IP người dùng cho rate limit.** Proxy chuyển `CF-Connecting-IP` / `X-Forwarded-For` mà
  Cloudflare gắn; backend cần `API_TRUST_PROXY_HEADERS=true` để đếm theo người hỏi chứ không theo
  proxy. Vì header này giả được, cổng giao diện chỉ mở trên `127.0.0.1` (compose), ra ngoài phải đi
  qua tunnel.
- **Không render HTML từ backend.** Câu trả lời, trích dẫn in dạng chữ (`white-space: pre-wrap`),
  không dùng `dangerouslySetInnerHTML`.
- **Test bằng `node --test`, không dùng vitest.** Node từ 22.18 chạy thẳng file `.ts`; vitest 4 và 5
  làm npm 10.9 lỗi khi giải peer dependency (`Cannot read properties of null (reading 'edgesOut')`).
  Import giữa các file trong `lib/` ghi rõ đuôi `.ts` (`allowImportingTsExtensions`).
- **Hai cách làm giao diện, tách theo root layout.** Khu quản trị dùng Tailwind v4 + shadcn/ui (Base UI)
  + Recharts (shadcn chart), token trong `app/(admin)/admin.css` (navy, màu "dấu son" vàng đồng cho việc
  cần xử lý, `light-dark()` cho bản tối, biến thể `dark` theo `data-theme`); người dùng chốt 27/11 vì giao
  diện CSS tay chưa đẹp. Trang công khai vẫn là CSS viết tay trong `app/globals.css` cho tới khi chuyển
  (branch riêng); Tailwind chỉ nạp ở root admin nên preflight không chạm trang công khai.
- **Font Be Vietnam Pro tải lúc xem trang** (thẻ `<link>` trong `app/components/DocumentHead.tsx`), không dùng
  `next/font` để build vẫn không cần mạng; mất mạng thì rơi về Inter, Roboto, Segoe UI. Màu chủ đạo
  xanh navy cho link, trích dẫn và trạng thái của Agent; teal cho logo và mọi nút hành động chính;
  xanh lá, vàng, đỏ chỉ cho hiệu lực và cảnh báo (biến CSS ở đầu `app/globals.css`, có bản tối).

## Cách chạy

Cần Node ≥ 22.18 (máy dev và image dùng 22.20.0). Trên máy ổ C đầy, đặt cache npm sang ổ khác trước:
`npm config set cache D:\datn\.npm-cache`.

```bash
cd web
npm ci                         # cài đúng phiên bản trong package-lock.json
cp .env.example .env.local     # API_URL=http://127.0.0.1:8090 (backend chạy bằng make api)
npm run dev                    # http://localhost:3000 (cổng bận thì Next tự chọn 3001)
```

Backend phải đang chạy (`make api`, xem `docs/huong-dan-chay.md` mục 3.8). GPU tắt thì trang vẫn
mở, câu hỏi nhận thông báo "Hệ thống tạm thời chưa trả lời được"; trang quản trị vẫn dùng được.

Bản production và Docker:

```bash
npm run build && npm start                     # build rồi chạy như production
# image Docker, từ gốc repo; backend chạy trên máy ở cổng 8090
docker compose -f docker/docker-compose.yml --profile ui up -d --build ui
# http://127.0.0.1:3000 ; đổi cổng: UI_PORT=3001, đổi backend: API_URL=http://...
```

Container gọi backend trên máy qua `host.docker.internal`. Trên Linux, `host.docker.internal` trỏ vào địa chỉ của Docker bridge (thường `172.17.0.1`), không
phải `127.0.0.1`, nên backend chạy bằng `make api` (mặc định `API_HOST=127.0.0.1`) không nhận kết
nối từ container và giao diện báo lỗi 502 ở mọi câu hỏi. Windows và macOS (Docker Desktop) không gặp
vì Docker Desktop tự chuyển tiếp vào `127.0.0.1` (review #133 W1):

```bash
make api API_HOST=0.0.0.0        # backend nghe mọi địa chỉ, container gọi được qua bridge
# Chặn cổng 8090 với mạng ngoài, chỉ mở cho mạng Docker (ufw; firewalld làm tương tự):
sudo ufw allow from 172.16.0.0/12 to any port 8090 proto tcp
sudo ufw deny 8090/tcp
curl -s http://172.17.0.1:8090/health   # từ máy: {"status":"ok"}
docker compose -f docker/docker-compose.yml --profile ui exec ui \
  node -e "fetch('http://host.docker.internal:8090/health').then(r=>r.text()).then(console.log)"
```

Không có tường lửa thì `0.0.0.0` mở API cho cả mạng LAN (kể cả `/admin/*`, chỉ còn lớp đăng nhập
chặn), nên đừng bỏ bước `ufw`. Demo qua Cloudflare Tunnel không cần mở thêm gì: tunnel trỏ vào cổng
3000 của giao diện, giao diện gọi backend trong máy.

Demo ra ngoài:
`cloudflared tunnel --url http://127.0.0.1:3000`, rồi chạy backend với
`API_TRUST_PROXY_HEADERS=true`. Tài khoản quản trị cấp bằng
`make create-admin EMAIL=...` (xem `src/lawrag/api/README.md`).

## Test

```bash
npm test             # node --test lib/**/*.test.ts: bộ đọc SSE, proxy, nhãn, lượt hội thoại, lỗi
npm run lint         # eslint (Next 16 không còn `next lint`)
npm run typecheck    # next typegen && tsc --noEmit
npm run build
```

CI chạy cả bốn lệnh trong job `web` (`.github/workflows/ci.yml`). Phần giao diện React chưa có test
tự động; thử tay theo kịch bản ở `docs/huong-dan-chay.md` mục 3.9.
