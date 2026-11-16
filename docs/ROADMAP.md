# ROADMAP — IELTS Coach AI (4 kỹ năng) · 4 tuần · 3 người

> Bản **đề xuất**. Nó mở rộng phạm vi MVP trong `docs/SPEC.md` §2 (hiện chỉ Reading + Vocab) lên cả 4 kỹ năng.
> Theo SPEC (đầu trang và §10.1), mọi thay đổi §5–§8 cần issue + leader duyệt. Phần "Thay đổi SPEC cần duyệt" ở cuối liệt kê cụ thể.

**Giả định (sửa nếu sai):** hôm nay thứ Hai 16/11/2026; nộp **thứ Hai 14/12/2026**. Đội 3 người, vai trò A–C ở bên dưới chỉ là nhãn, chưa gán tên (repo hiện có chủ repo + 2 collaborator `Ignaciol0`, `TriRvn`). Sản phẩm nộp = code + báo cáo + demo.

---

## 1. Nguyên tắc để kịp 4 tuần

1. **Lát cắt mỏng cho cả 4 kỹ năng trước, đẹp sau.** Hết tuần 3 phải có luồng chạy được từ UI cho mỗi kỹ năng (đường hạnh phúc). Tuần 4 chỉ sửa lỗi, đo đạc, viết báo cáo.
2. **Chấm điểm tách theo loại bài.**
   - Có đáp án đúng (Reading, Listening, Vocab): chấm bằng luật như SPEC §8, không dùng LLM.
   - Không có đáp án đúng (Writing, Speaking): chấm bằng LLM theo rubric, luôn gắn nhãn **"ước lượng"**, có kiểm chứng schema. Đây là ngoại lệ có chủ đích so với "LLM không chấm điểm" trong SPEC; cần ghi lại ở SPEC v2.
3. **Dữ liệu tự crawl nhưng chỉ từ nguồn được phép dùng lại** (mục 3). Quy tắc SPEC §10.7 vẫn giữ: không lấy sách/đề IELTS có bản quyền, trường `source` bắt buộc.
4. **Chia việc theo thư mục** để ít xung đột merge. PR nhỏ (< ~300 dòng), conventional commits, CI xanh mới review. Mỗi người tự làm trang Streamlit cho kỹ năng của mình, không có vai UI riêng.

## 2. Vai trò và thư mục sở hữu

| Vai | Phụ trách | Thư mục chính |
|---|---|---|
| **A — Leader** | RAG core (`chunk_passage`, `retrieve`), backend Reading/Vocab/Listening, tiến độ học, SPEC v2, review PR, tích hợp, báo cáo, slide, demo; trang Listening và Tiến độ | `rag/`, `scoring/`, `docs/`, `api/routes/` (passages, questions, score, vocab, listening, learners) |
| **B — Dữ liệu & nội dung** | Crawler, làm sạch, gắn nhãn, QA dữ liệu, audio Listening, prompt Speaking/Writing, mở rộng Vocab, README; khung Streamlit + trang Reading, Vocab | `crawler/` (mới), `data/`, `scripts/`, `ui/` (khung, Reading, Vocab) |
| **C — Backend/AI** | Writing và Speaking (backend + trang), schema và bảng DB, rubric LLM, ASR | `generation/`, `writing/` và `speaking/` (mới), `db/`, `schemas.py`, `api/routes/` (writing, speaking), `ui/` (Writing, Speaking) |

Ghi chú: thay đổi `schemas.py` và `db/` cần A review vì mọi vai đều phụ thuộc vào đó. Với 3 người, phạm vi đã được thu gọn: Speaking chỉ Part 1–2 (Part 3 là mục mở rộng), chỉ tiêu dữ liệu giảm nhẹ (xem mục 5).

## 3. Chiến lược crawl dữ liệu (đã chọn nguồn, cần kiểm tra lại ToS từng nguồn)

> Không phải tư vấn pháp lý. Trước khi crawl mỗi nguồn: đọc điều khoản, kiểm tra `robots.txt`, ưu tiên API chính thức, ghi giấy phép vào `docs/DATA_SOURCES.md`.

| Nguồn | Dùng cho | Giấy phép (đọc trang chính thức ngày 16/11/2026, người thêm nguồn phải đọc lại) | Ghi chú |
|---|---|---|---|
| Wikipedia (MediaWiki API) | Reading band 6–8, ý tưởng đề Writing | CC BY-SA 4.0 (và GFDL) | Phải ghi nguồn; bản chuyển thể giữ CC BY-SA; chỉ lấy văn bản, không lấy ảnh |
| Wikinews | Reading dạng tin | CC BY 4.0 (sau 16/12/2024), CC BY 2.5 (2005 đến 2024) | Ghi nguồn; cần thêm `CC-BY-2.5` vào danh sách giấy phép cho phép (SPEC v2); khối lượng bài nhỏ |
| VOA Learning English | Listening (có audio + transcript), Reading band 5–6 | Public domain với nội dung do VOA tự sản xuất | Loại bài có nguồn AP/Reuters/AFP hoặc tài liệu bên thứ ba; ghi nguồn VOA; trình độ đơn giản hóa, không phủ band 7–8 |
| Bài tự viết / do đội thu âm | Listening band cao, Writing/Speaking prompt | Của đội | Dùng khi nguồn ngoài không đủ; viết từ danh sách chủ đề, không chép từ ngân hàng đề |

Ứng viên chưa duyệt: Simple English Wikipedia, PLOS (CC BY 4.0, văn bản có thể quá khó), NASA (chưa rõ giấy phép phần chữ). Chi tiết và nhật ký xác minh: `docs/DATA_SOURCES.md`.

**Tránh:** OpenStax (CC BY-NC-SA 4.0, cấm thương mại; bản nháp trước của tài liệu này ghi nhầm là CC BY), TED (CC BY-NC-ND, cấm phái sinh và cấm scrape), đề/sách IELTS, Cambridge, British Council, IDP, BBC, báo thương mại, các trang cấm crawl trong ToS.

**Hệ quả:** bỏ OpenStax nên Reading band 7–8 chủ yếu lấy từ Wikipedia và bài tự viết, đây là phần yếu nhất của dữ liệu. Có cho phép nguồn NonCommercial trong bản demo bài tập hay không là quyết định của leader (xem `docs/DATA_SOURCES.md` mục 8).

**Pipeline crawler (B làm, tái dùng phần lớn code hiện có):**
`fetch (robots + rate-limit + cache thô) → làm sạch → khử trùng → kiểm tra giấy phép → gắn topic/difficulty → sinh câu hỏi (generation/ có kiểm tra evidence) → người duyệt → validate_data → ingest`

- Gắn `difficulty`: kết hợp chỉ số độ khó đọc (ví dụ Flesch–Kincaid, tần suất từ) và LLM; **chưa kiểm chứng độ chính xác**, cần đối chiếu tay trên ~20 mẫu ở tuần 2.
- Mỗi người trong đội duyệt tay ~10 passage/câu hỏi (chống ảo giác, đúng quy tắc evidence trong SPEC §9).
- Audio Listening: ưu tiên VOA (nếu giấy phép xác nhận) hoặc đội tự thu. TTS cục bộ (Piper/Kokoro) là phương án dự phòng, cần xác minh giấy phép model. Tránh dịch vụ TTS không chính thức.

## 4. Mức tối thiểu của từng kỹ năng ("xong" nghĩa là gì)

| Kỹ năng | Bản tối thiểu để demo |
|---|---|
| **Reading** | chọn topic → đọc passage → trả lời → chấm luật → giải thích (đã có backend; cần RAG core + UI) |
| **Vocab** | quiz trắc nghiệm theo topic/band (đã có backend; cần UI + thêm từ) |
| **Listening** | phát audio → câu hỏi fill_blank/MCQ sinh từ transcript → chấm luật như Reading |
| **Writing** | đề Task 2 → nhập bài, đếm từ, hẹn giờ → rubric LLM (TR, CC, LR, GRA) → band ước lượng + nhận xét + lịch sử |
| **Speaking** | câu hỏi Part 1/2 (Part 3 là mục mở rộng) → ghi âm → ASR (faster-whisper) → chỉ số lưu loát (tốc độ nói, ngắt nghỉ, từ đệm) + rubric LLM trên transcript |

Trung thực về giới hạn: **không chấm phát âm** (Pronunciation) ở bản này, chỉ gợi ý gần đúng; Task 1 (biểu đồ) của Writing là mục mở rộng.

## 5. Kế hoạch theo tuần

Chỉ tiêu dữ liệu cho đội 3 người: Reading ≥ 100 passage đã ingest (≥ 30 duyệt tay), Listening ≥ 8, Writing ≥ 15 đề, Speaking ≥ 30 câu (Part 1–2), Vocab ≥ 100 từ.

### Tuần 1 (16/11–22/11) — Nền tảng và hợp đồng
| Ai | Việc | Xong khi |
|---|---|---|
| A | Hoàn thành `chunk_passage` rồi `retrieve`; SPEC v2 merge; quản lý milestone + issue W1–W4 | test `needs_rag_core` xanh; SPEC v2 được duyệt **trước thứ Tư 18/11** để các vai khác làm song song |
| B | Khung crawler (robots, rate-limit, cache, trường giấy phép); `docs/DATA_SOURCES.md` ký duyệt; nguồn đầu tiên (Wikipedia API + VOA Learning English); khung Streamlit 5 trang + luồng Reading gọi API | ≥ 30 văn bản sạch, mỗi cái có `source` + giấy phép; chạy được `uv run streamlit run ui/app.py` |
| C | Schema + bảng DB cho Writing/Listening/Speaking (A review); prompt rubric Writing v1; `POST /writing/submit` với LLM mock | test xanh, JSON bị lỗi thì retry 1 lần rồi trả 502 |

**Cổng cuối tuần (Chủ nhật 22/11):** CI xanh, SPEC v2 đã merge, RAG core xong, ≥ 30 văn bản crawl sạch, UI hiện được luồng Reading.

### Tuần 2 (23/11–29/11) — Dữ liệu quy mô + Writing/Listening lõi
| Ai | Việc | Xong khi |
|---|---|---|
| A | Ingest dữ liệu thật; `/passages/search` chạy thật; bắt đầu bộ 20 query đánh giá retrieval; Listening backend (ingest, `/listening/*`, chấm luật) trên bảng của C | tìm được passage theo topic/difficulty/câu hỏi tự do; `/listening/*` có test |
| B | Crawl ≥ 150 ứng viên Reading + audio/transcript Listening; sinh câu hỏi + kiểm tra evidence; cả đội chia nhau duyệt tay; hoàn thiện trang Reading + Vocab | ≥ 100 passage đã ingest, ≥ 30 đã duyệt tay |
| C | Writing end-to-end + lịch sử; trang Writing (textarea, đếm từ, hẹn giờ, hiển thị nhận xét) | `/writing/*` có test, LLM luôn mock trong CI; demo Writing từ UI |

**Cổng (29/11):** demo Reading + Vocab + Writing từ UI, ≥ 100 passage trong Chroma, Listening backend trả audio + câu hỏi.

### Tuần 3 (30/11–6/12) — Speaking, Listening UI, tiến độ
| Ai | Việc | Xong khi |
|---|---|---|
| A | Trang Listening (audio player); `GET /learners/{id}/progress` gộp các module + trang Tiến độ; cân chunk size/overlap theo số liệu eval; review | số hit@3/MRR đầu tiên (thật, không bịa); trang Listening + Tiến độ chạy được |
| B | Vòng crawl bổ sung cho topic còn thiếu; bộ câu hỏi Speaking Part 1/2 (≥ 30, tự viết); mở rộng Vocab từ corpus | phân bố topic/độ khó cân bằng |
| C | Speaking: nhận file audio, faster-whisper, chỉ số lưu loát, rubric LLM; trang Speaking (ghi âm, đếm giờ Part 2: 1 phút chuẩn bị + 2 phút nói) | `POST /speaking/submit` chạy trên máy thật với audio mẫu |

**Cổng (Chủ nhật 6/12) = ĐÓNG BĂNG TÍNH NĂNG:** mỗi kỹ năng có luồng chạy được từ UI. Từ đây chỉ sửa lỗi. Nếu kỹ năng nào trễ, cắt theo mục 6 thay vì dời mốc.

### Tuần 4 (7/12–13/12) — Đánh giá, hoàn thiện, nộp
| Ai | Việc | Xong khi |
|---|---|---|
| A | Chốt số liệu retrieval; báo cáo (kiến trúc Mermaid, giới hạn, đánh giá); slide; kịch bản demo | báo cáo bản nháp thứ Tư 9/12 |
| B | Dọn dữ liệu, kiểm tra giấy phép lần cuối, bảng nguồn trong báo cáo; README chạy từ số 0 < 15 phút | `DATA_SOURCES.md` đầy đủ; README thử trên máy sạch |
| C | Sanity check chấm Writing (so với ≥ 10 bài có band người chấm, nếu có) và ASR (WER trên vài mẫu); logging, thông báo lỗi thân thiện | số liệu trung thực, ghi rõ giới hạn |
| Cả đội | Bug bash thứ Năm 10/12; quay video demo dự phòng | tập demo 2 lần |

**Mốc:** khóa code thứ Sáu 11/12 · tập demo 12–13/12 · đệm 14/12 · **nộp 14/12**.

## 6. Nếu trễ: cắt theo thứ tự này

1. Writing Task 1 (biểu đồ) · 2. Gợi ý ôn tập dựa trên lỗi lặp lại · 3. Speaking Part 3 (đã là mục mở rộng) và chỉ số phát âm gần đúng · 4. Listening nhiều section (chỉ giữ một dạng) · 5. Trau chuốt UI.

**Không cắt:** crawler + dữ liệu, chấm điểm bằng luật, kiểm tra evidence, giấy phép dữ liệu.

## 7. Thay đổi SPEC cần duyệt (SPEC v2)

- **§2:** đưa Writing, Listening, Speaking vào phạm vi; bỏ "Any LLM-based grading" cho Writing/Speaking, giữ cho Reading/Listening/Vocab.
- **§3:** thêm `faster-whisper` (ASR), thêm thư viện crawler (httpx + trafilatura hoặc tương đương, cần chọn).
- **§6:** thêm hợp đồng dữ liệu cho `listening_item` (audio, transcript, câu hỏi), `writing_prompt`/`writing_submission`, `speaking_prompt`/`speaking_attempt`; mở rộng `module` trong `attempts` thành `reading | vocab | listening | writing | speaking`.
- **§7:** thêm `GET /listening/items`, `POST /writing/submit`, `GET /writing/prompts`, `GET /speaking/prompts`, `POST /speaking/submit`; mở rộng `/score` cho `module="listening"`.
- **§8:** thêm rubric Writing/Speaking (bốn tiêu chí, thang 0–9, bước 0.5) và quy tắc "trả về JSON, có kiểm chứng, nhãn ước lượng".
- **§10.7 (và câu tương ứng trong README):** hiện ghi passage phải "original, self-written". Crawl từ nguồn CC/public domain mâu thuẫn với câu này, nên cần sửa thành "tự viết **hoặc** có giấy phép cho phép dùng lại, kèm ghi nguồn và giấy phép trong `source`". Nếu không sửa, đội sẽ vi phạm chính quy tắc của mình.
- **§1–§2:** đội 3 người (A/B/C), Speaking chỉ Part 1–2.
- **§11:** thay danh sách phase bằng bốn mốc tuần ở trên.

## 8. Rủi ro chính

| Rủi ro | Giảm thiểu |
|---|---|
| Phạm vi quá lớn cho 4 tuần và 3 người | lát cắt mỏng + danh sách cắt (mục 6) + cổng cuối mỗi tuần; Speaking chỉ Part 1–2; chỉ tiêu dữ liệu đã giảm |
| Nguồn dữ liệu có bản quyền / ToS cấm crawl | chỉ dùng nguồn trong bảng mục 3; xác minh từng nguồn trước khi crawl; ghi giấy phép |
| LLM chấm Writing/Speaking lệch và không ổn định | nhãn "ước lượng"; chạy nhiều lần lấy trung vị; đối chiếu mẫu có điểm người chấm; nêu rõ trong báo cáo |
| Chi phí/hạn mức API | cache theo `(passage_id, prompt_version)` như SPEC §9; mock trong CI; mỗi người dùng key riêng, không commit |
| ASR chậm trên CPU | dùng model nhỏ (base/small), file ngắn; thử sớm trong tuần 3 |
| Xung đột merge giữa 3 người | sở hữu theo thư mục (mục 2), CODEOWNERS, PR nhỏ, rebase hằng ngày |
| Một người nghỉ/bận (đội chỉ 3 người, không có dự phòng) | mỗi vai có người đọc/review chéo; A nắm hợp đồng dữ liệu; cắt phạm vi theo mục 6 sớm, không đợi tuần 4 |

## 9. Nhịp làm việc của đội

- Họp đứng 15 phút mỗi ngày (hôm qua / hôm nay / vướng gì).
- Demo nội bộ mỗi Chủ nhật theo "cổng" của tuần; không đạt cổng thì quyết định cắt gì ngay hôm đó.
- Mỗi PR ghi trung thực: test nào bị skip, việc nào chưa làm (SPEC §10.8).
