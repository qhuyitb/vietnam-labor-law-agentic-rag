# Soát mẫu tiêu đề và tóm tắt do máy sinh cho Điều không tiêu đề

Việc của TODO GĐ 2 ("Soát thủ công mẫu tiêu đề/tóm tắt do máy sinh"), PR #60. Cache:
`data/processed/generated_article_metadata.jsonl` (664 Điều, `Qwen/Qwen3-14B-AWQ`, sinh 2026-10-15, lấy bằng
`make metadata-pull`). Tiêu đề/tóm tắt chỉ dùng cho embedding và hiển thị, không dùng làm trích dẫn.

**Cách rút mẫu (2026-10-22):** 664 Điều chia hai tầng theo năm ban hành: trước 2010 (644 Điều, chủ yếu
văn bản thập niên 1990 soạn không đặt tên Điều) và từ 2010 (20 Điều, văn bản ngắn 2–4 Điều kiểu
"Điều 1. Ban hành...", "Điều 3. Hiệu lực..."). Sắp theo `article_id`, `random.Random(20261022)` rút 15
Điều tầng đầu và 5 Điều tầng sau. Nguyên văn dưới đây cắt ở 1.500 ký tự.

**Tiêu chí:** (1) tiêu đề đúng chủ đề, không thêm điều kiện/đối tượng/hệ quả không có trong nguồn;
(2) tóm tắt không sai nội dung; thiếu ý thì ghi riêng, vì thiếu ít hại hơn sai.

Cột *Kết luận người soát*: `đạt`, `thiếu ý`, `sai` kèm lý do.

## Tổng hợp

| # | article_id | Văn bản | Điều | Tiêu đề máy sinh | Nhận xét sơ bộ (Claude) | Kết luận người soát |
|---|---|---|---|---|---|---|
| 1 | `1987:14` | Nghị định 233-HĐBT (1990-06-22) | 14 | Chấm dứt hợp đồng lao động | Tiêu đề đúng. Tóm tắt bỏ sót hai ý: xí nghiệp bị buộc ngừng hoạt động/giải thể/thanh lý (khoản 3), và hình phạt khiến người lao động không tiếp tục được công việc (khoản 4). | thiếu ý — Tóm tắt bỏ sót các trường hợp giấy phép đầu tư hết hạn/bị hủy, xí nghiệp ngừng hoạt động/giải thể/thanh lý và người lao động bị hình phạt không thể tiếp tục công việc. |
| 2 | `831:6` | Nghị định 18/NĐ (1954-11-17) | 6 | Phụ cấp thương tật theo hạng | Đúng. Tóm tắt chung chung, chỉ nêu các ý mà không có số (1/3, 2 năm); chấp nhận được cho mục đích tìm kiếm. | đạt — Tiêu đề đúng; tóm tắt khái quát nhưng không sai nội dung chính. |
| 3 | `12969:43` | Nghị định 190/2007/NĐ-CP (2007-12-28) | 43 | Trách nhiệm hướng dẫn và thực hiện Nghị định | Đúng. | đạt — Tiêu đề và tóm tắt phản ánh đúng trách nhiệm của các cơ quan. |
| 4 | `10427:73` | Bộ luật Không số (1994-06-23) | 73 | Ngày nghỉ lễ hưởng nguyên lương | Đúng, đủ các ngày lễ và quy tắc nghỉ bù. | đạt — Tiêu đề đúng; tóm tắt nêu đủ các ngày lễ và quy tắc nghỉ bù. |
| 5 | `10197:9` | Nghị định 197-CP (1994-12-31) | 9 | Trích thưởng từ lợi nhuận cho người lao động | Đúng. Tóm tắt không nêu mức cụ thể (6 tháng, 1 tháng, 10%) nhưng không sai. | đạt — Tiêu đề đúng; tóm tắt không nêu mức thưởng cụ thể nhưng không sai. |
| 6 | `11591:21` | Pháp lệnh Không số (1991-09-09) | 21 | Bệnh nghề nghiệp và quy định xử lý | Tiêu đề có chữ "xử lý" không có trong nguồn: nguồn nói điều trị, khám định kỳ, hồ sơ sức khỏe, cấm làm tiếp ở môi trường gây bệnh. Tóm tắt đúng. | sai — Cụm “quy định xử lý” không sát nội dung Điều 21, vốn quy định về bệnh nghề nghiệp và việc bảo vệ sức khỏe người lao động. |
| 7 | `11591:10` | Pháp lệnh Không số (1991-09-09) | 10 | Tiêu chuẩn an toàn lao động cho thiết bị, vật tư | Đúng; tóm tắt gần như chép lại nguyên văn, bỏ chỗ dẫn "danh mục theo Điều 8". | đạt — Tiêu đề đúng; tóm tắt nêu các yêu cầu an toàn và đăng ký chính. |
| 8 | `11591:15` | Pháp lệnh Không số (1991-09-09) | 15 | Phương tiện bảo vệ cá nhân cho người lao động | Đúng. | đạt — Tiêu đề và tóm tắt phản ánh đúng quy định về phương tiện bảo vệ cá nhân. |
| 9 | `1005:11` | Luật 108-SL/L10 (1957-11-05) | 11 | Thuyên chuyển hoặc thôi việc ủy viên Công đoàn | Đúng. | đạt — Tiêu đề đúng; tóm tắt nêu điều kiện cần có sự thỏa thuận của Công đoàn. |
| 10 | `6983:10` | Nghị định 152/1999/NĐ-CP (1999-09-20) | 10 | Quyền lợi và nghĩa vụ của người lao động đi làm việc ở nước ngoài | Đúng nhưng tóm tắt gần như không thêm thông tin (Điều này chủ yếu là dẫn chiếu sang Điều 8, 9). | đạt — Tiêu đề và tóm tắt khái quát đúng nội dung chính về quyền lợi, nghĩa vụ của người lao động đi làm việc ở nước ngoài. |
| 11 | `10427:2` | Bộ luật Không số (1994-06-23) | 2 | Áp dụng Bộ Luật Lao động | Đúng ý; tiêu đề "Đối tượng áp dụng" sẽ sát kiểu tên Điều trong luật hơn. | đạt — Tiêu đề đúng ý; “Đối tượng áp dụng” có thể cụ thể hơn nhưng không bắt buộc. |
| 12 | `10427:110` | Bộ luật Không số (1994-06-23) | 110 | Đào tạo lao động nữ, ưu đãi thuế doanh nghiệp sử dụng lao động nữ | Đúng. | đạt — Tiêu đề và tóm tắt phản ánh đúng hai nội dung của Điều 110. |
| 13 | `11446:1` | Nghị định 370/HĐBT (1991-11-09) | 1 | Ban hành Quy chế đưa lao động Việt Nam đi làm việc có thời hạn ở nước ngoài | Đúng. | đạt — Tiêu đề và tóm tắt đúng nội dung ban hành Quy chế. |
| 14 | `107527:2` | Quyết định 950-TC/HCSN (1996-10-16) | 2 | Phân phối và quản lý phí quản lý theo dự án | Đúng phần a; tóm tắt bỏ phần b (quản lý, quyết toán kinh phí), tiêu đề thì có nêu "quản lý". | thiếu ý — Tóm tắt bỏ phần b về quản lý và quyết toán kinh phí. |
| 15 | `14840:60` | Nghị định 152/2006/NĐ-CP (2006-12-22) | 60 | Hướng dẫn thực hiện nghị định | Đúng. | đạt — Tiêu đề phù hợp; tóm tắt nêu hai trách nhiệm hướng dẫn chính. |
| 16 | `70824:4` | Nghị quyết 93/2015/QH13 (2015-06-22) | 4 | Hiệu lực thi hành Nghị quyết | Đúng. | đạt — Tiêu đề và tóm tắt đúng nội dung về hiệu lực thi hành. |
| 17 | `26240:5` | Quyết định 471/QĐ-TTg (2011-03-30) | 5 | Trợ cấp lao động từ quỹ tài chính doanh nghiệp | Đúng. | đạt — Tiêu đề phản ánh đúng nội dung chính về trợ cấp cho người lao động từ quỹ tài chính hợp pháp của doanh nghiệp. |
| 18 | `30339:2` | Thông tư 36/2012/TT-BLĐTBXH (2012-12-28) | 2 | Trách nhiệm bảo đảm chế độ lao động | Đúng; tiêu đề hơi rộng (nguồn: chế độ bảo hộ lao động, tiền lương, BHXH cho nghề nặng nhọc, độc hại). | đạt — Tiêu đề và tóm tắt khái quát đúng nội dung về chế độ bảo hộ lao động, tiền lương và bảo hiểm xã hội. |
| 19 | `26943:2` | Thông tư 133/2011/TT-BTC (2011-09-28) | 2 | Hiệu lực và thay thế văn bản | Đúng. | thiếu ý — Tóm tắt bỏ quy định phản ánh vướng mắc trong quá trình thực hiện về Bộ Tài chính để được xem xét, hướng dẫn. |
| 20 | `70824:3` | Nghị quyết 93/2015/QH13 (2015-06-22) | 3 | Giám sát thực hiện Nghị quyết | Đúng nhưng tóm tắt mơ hồ ("các cơ quan, tổ chức"), không nêu cơ quan nào giám sát, tổ chức nào tuyên truyền. | thiếu ý — Tóm tắt quá khái quát, không nêu rõ các cơ quan giám sát và các tổ chức tham gia tuyên truyền, vận động. |

Kết quả soát người trên 20 Điều: 15 đạt, 4 thiếu ý (#1, #14, #19, #20) và 1 sai (#6). Một tiêu đề
dùng cụm từ không sát nguồn (#6); bốn tóm tắt bỏ sót hoặc khái quát thiếu ý (#1, #14, #19, #20).
Nhận xét sơ bộ: không thấy tiêu đề hay tóm tắt nào bịa số liệu, điều kiện hay đối tượng.
Các Điều thủ tục
(hiệu lực, trách nhiệm thi hành) ra tiêu đề chung chung, đúng nhưng ít giúp tìm kiếm.

## Chi tiết

### 1. `1987:14`: Nghị định 233-HĐBT (1990-06-22), Điều 14

*Nghị định số 233-HĐBT Ban hành Quy chế lao động đối với các xí nghiệp có vốn đầu tư nước ngoài*

- **Tiêu đề máy sinh:** Chấm dứt hợp đồng lao động
- **Tóm tắt máy sinh:** Hợp đồng lao động chấm dứt khi hết hạn, công việc hoàn thành, hai bên thoả thuận, giấy phép đầu tư hết hạn hoặc người lao động bị kết án tù giam trên 6 tháng hoặc chết.

Nguyên văn:

```text
Điều 14
Hợp đồng lao động đương nhiên chấm dứt khi có một trong những trường hợp sau đây:
1- Hợp đồng lao động hết hạn hoặc công việc thoả thuận theo hợp đồng đã hoàn thành.
2- Hai bên cùng thoả thuận chấm dứt hợp đồng lao động.
3- Giấy phép đầu tư hết hạn hoặc bị huỷ, xí nghiệp bị buộc ngừng hoạt động, bị giải thể, bị thanh lý.
4- Người lao động bị kết án tù giam trên 6 tháng hoặc bị một hình phạt của Toà án buộc người đó không tiếp tục được công việc đang làm.
5- Người lao động chết.
```

### 2. `831:6`: Nghị định 18/NĐ (1954-11-17), Điều 6

*Nghị định số 18/NĐ Sửa đổi lại chế độ lương hưu thương tật thành phụ cấp thương tật*

- **Tiêu đề máy sinh:** Phụ cấp thương tật theo hạng
- **Tóm tắt máy sinh:** Điều 6 quy định về việc hưởng phụ cấp thương tật theo hạng thương tật, thời gian hưởng, điều kiện giảm phụ cấp và tỷ lệ phụ cấp theo hạng thương tật.

Nguyên văn (cắt, đủ 1995 ký tự):

```text
Điều 6.
1. Tiền phụ cấp thương tật giả suốt đời cho thương binh có thương tật vĩnh viễn. Đối với những thương binh nào có thương tật tạm thời, mà sau khi khám lại, nếu thương tật giảm không đủ để xếp vào một hạng thương tật nào, sẽ không trả phụ cấp thương tật nữa.
2. Thương binh có thương tật thuộc các hạng đặc biệt và hạng 1 được giữ nguyên phụ cấp thương tật mãi mãi.
3. Thương binh có thương tật thuộc các hạng 2, 3, 4, 5, nếu về hậu phương làm ăn sinh sống hay về nhà an dưỡng thì sau 2 năm kể từ ngày về tới địa phương, tiền phụ cấp thương tật sẽ giảm đi 1/3 (dù là thương tật vĩnh viễn hay thương tật tạm thời). Nhưng nếu hết hạn 2 năm mà hoàn cảnh sinh hoạt của thương binh còn túng thiếu và do dân chủ bình nghị công nhận thì thương binh có thể được gia thêm hạn lĩnh toàn bộ phụ cấp thương tật. Việc gia thêm hạn lĩnh toàn bộ phụ cấp thương tật cứ 2 năm xét lại một lần.
4. Thương binh có thương tật thuộc bất cứ hạng nào, nếu còn tại ngũ hay công tác tại cơ quan chính quyền, đoàn thể thì trong thời gian còn tại ngũ hay công tác được hưởng toàn bộ phụ cấp thương tật (theo tiêu chuẩn ấn định trong điều 5 đoạn 1).
5. Đối với thời gian trước khi thi hành chế độ phụ cấp thương tật này những thương binh nào mà trước đây chưa có tỷ lệ thương tật thì nay chỉ cần xếp hạng thương tật, cơ quan chuẩn cấp phụ cấp thương tật sẽ căn cứ vào bảng đối chiếu tỷ lệ thương tật và các hạng thương tật mà tính số lương hưu thương tật cho thời gian đó như sau:
| - Thương binh thương tật hạng đặc biệt  […]
```

### 3. `12969:43`: Nghị định 190/2007/NĐ-CP (2007-12-28), Điều 43

*Nghị định số 190/2007/NĐ-CP Hướng dẫn một số điều của Luật bảo hiểm xã hội về bảo hiểm xã hội tự nguyện*

- **Tiêu đề máy sinh:** Trách nhiệm hướng dẫn và thực hiện Nghị định
- **Tóm tắt máy sinh:** Bộ Lao động - Thương binh và Xã hội hướng dẫn thực hiện Nghị định. Bảo hiểm xã hội Việt Nam tổ chức thực hiện các quy định tại Nghị định. Các Bộ trưởng, Thủ trưởng cơ quan ngang Bộ, Thủ trưởng cơ quan thuộc Chính phủ, Chủ tịch Ủy ban nhân dân tỉnh, thành phố trực thuộc Trung ương chịu trách nhiệm thi hành Nghị định.

Nguyên văn:

```text
Điều 43.
1. Bộ Lao động - Thương binh và Xã hội chịu trách nhiệm hướng dẫn thực hiện Nghị định này.
2. Bảo hiểm xã hội Việt Nam tổ chức thực hiện các quy định tại Nghị định này.
3. Các Bộ trưởng, Thủ trưởng cơ quan ngang Bộ, Thủ trưởng cơ quan thuộc Chính phủ, Chủ tịch Ủy ban nhân dân tỉnh, thành phố trực thuộc Trung ương chịu trách nhiệm thi hành Nghị định này./.
```

### 4. `10427:73`: Bộ luật Không số (1994-06-23), Điều 73

*Bộ luật Lao động số Không số*

- **Tiêu đề máy sinh:** Ngày nghỉ lễ hưởng nguyên lương
- **Tóm tắt máy sinh:** Người lao động được nghỉ làm việc, hưởng nguyên lương vào các ngày lễ như Tết dương lịch, Tết âm lịch, Ngày Chiến thắng, Ngày Quốc tế lao động và Ngày Quốc khánh. Nếu ngày nghỉ trùng với ngày nghỉ hàng tuần, được nghỉ bù vào ngày tiếp theo.

Nguyên văn:

```text
Điều 73.
Người lao động được nghỉ làm việc, hưởng nguyên lương những ngày lễ sau đây:
- Tết dương lịch: một ngày (ngày 1 tháng 1 dương lịch).
- Tết âm lịch: bốn ngày (một ngày cuối năm và ba ngày đầu năm âm lịch).
- Ngày Chiến thắng: một ngày (ngày 30 tháng 4 dương lịch).
- Ngày Quốc tế lao động: một ngày (ngày 1 tháng 5 dương lịch).
- Ngày Quốc khánh: một ngày (ngày 2 tháng 9 dương lịch).
Nếu những ngày nghỉ nói trên trùng vào ngày nghỉ hàng tuần thì người lao động được nghỉ bù vào ngày tiếp theo.
```

### 5. `10197:9`: Nghị định 197-CP (1994-12-31), Điều 9

*Nghị định số 197-CP Quy định chi tiết và hướng dẫn thi hành một số điều của Bộ luật Lao động về tiền lương*

- **Tiêu đề máy sinh:** Trích thưởng từ lợi nhuận cho người lao động
- **Tóm tắt máy sinh:** Quy định về mức trích thưởng từ lợi nhuận còn lại sau khi hoàn thành nghĩa vụ với Nhà nước cho người lao động làm việc từ 1 năm trở lên. Mức thưởng được quy định khác nhau tùy loại doanh nghiệp.

Nguyên văn:

```text
Điều 9.
Việc trích thưởng từ lợi nhuận còn lại (sau khi đã hoàn thành nghĩa vụ với Nhà nước) để thưởng cho người lao động làm việc tại doanh nghiệp từ 1 năm trở lên theo Điều 64 của Bộ Luật lao động được quy định như sau:
1- Đối với doanh nghiệp, tổ chức kinh doanh, dịch vụ thuộc thành phần kinh tế quốc doanh, mức tiền thưởng tối đa không quá 6 tháng tiền lương theo hợp đồng lao động.
2- Đối với doanh nghiệp có vốn đầu tư nước ngoài, doanh nghiệp trong Khu chế xuất, Khu công nghiệp, mức tiền thưởng do hai bên thoả thuận, nhưng không thấp hơn 1 tháng tiền lương theo hợp đồng lao động.
3- Đối với doanh nghiệp tư nhân, mức tiền thưởng do hai bên thoả thuận, nhưng mức trích thưởng ít nhất là 10% lợi nhuận.
```

### 6. `11591:21`: Pháp lệnh Không số (1991-09-09), Điều 21

*Pháp lệnh số Không số Bảo hộ lao động*

- **Tiêu đề máy sinh:** Bệnh nghề nghiệp và quy định xử lý
- **Tóm tắt máy sinh:** Bệnh nghề nghiệp là bệnh phát sinh do điều kiện lao động có hại. Danh mục bệnh nghề nghiệp do Hội đồng bộ trưởng quy định. Người bị bệnh nghề nghiệp được điều trị, khám sức khỏe định kỳ và không được tiếp tục làm việc ở môi trường gây bệnh.

Nguyên văn:

```text
Điều 21
Bệnh nghề nghiệp là bệnh phát sinh do tác động của điều kiện lao động có hại đối với người lao động. Danh mục các loại bệnh nghề nghiệp do Hội đồng bộ trưởng quy định.
Người bị bệnh nghề nghiệp được điều trị bệnh chu đáo, được khám sức khoẻ định kỳ, có hồ sơ sức khoẻ theo quy định của Bộ Y tế. Không được sử dụng người đang bị bệnh nghề nghiệp tiếp tục làm việc ở môi trường đã gây ra bệnh.
```

### 7. `11591:10`: Pháp lệnh Không số (1991-09-09), Điều 10

*Pháp lệnh số Không số Bảo hộ lao động*

- **Tiêu đề máy sinh:** Tiêu chuẩn an toàn lao động cho thiết bị, vật tư
- **Tóm tắt máy sinh:** Việc sản xuất, sử dụng, bảo quản, vận chuyển các loại máy, thiết bị, vật tư, năng lượng, điện, hoá chất, thuốc trừ sâu, diệt cỏ, diệt chuột, phân bón; việc thay đổi công nghệ, nhập khẩu công nghệ mới phải tuân theo tiêu chuẩn an toàn lao động, vệ sinh lao động. Các loại có yêu cầu nghiêm ngặt về an toàn, vệ sinh phải được khai báo, đăng ký với cơ quan thanh tra Nhà nước về an toàn lao động hoặc vệ sinh lao động.

Nguyên văn:

```text
Điều 10
Việc sản xuất, sử dụng, bảo quản, vận chuyển các loại máy, thiết bị, vật tư, năng lượng, điện, hoá chất, thuốc trừ sâu, diệt cỏ, diệt chuột, phân bón; việc thay đổi công nghệ, nhập khẩu công nghệ mới phải được thực hiện theo tiêu chuẩn an toàn lao động, vệ sinh lao động; đối với các loại có yêu cầu nghiêm ngặt về an toàn, vệ sinh thuộc danh mục theo quy định tại Điều 8 của Pháp lệnh này, thì phải được khai báo, đăng ký với cơ quan thanh tra Nhà nước về an toàn lao động, hoặc vệ sinh lao động.
```

### 8. `11591:15`: Pháp lệnh Không số (1991-09-09), Điều 15

*Pháp lệnh số Không số Bảo hộ lao động*

- **Tiêu đề máy sinh:** Phương tiện bảo vệ cá nhân cho người lao động
- **Tóm tắt máy sinh:** Người lao động làm công việc có yếu tố nguy hiểm, độc hại phải được trang bị phương tiện bảo vệ cá nhân đạt tiêu chuẩn chất lượng, quy cách do Nhà nước ban hành. Việc trang bị thực hiện theo quy định của Bộ Lao động - Thương binh và Xã hội.

Nguyên văn:

```text
Điều 15
Người lao động làm công việc có yếu tố nguy hiểm, độc hại phải được trang bị phương tiện bảo vệ cá nhân.
Phương tiện bảo vệ cá nhân phải đạt tiêu chuẩn chất lượng, quy cách đã được Nhà nước ban hành. Việc trang bị phương tiện bảo vệ cá nhân cho người lao động thực hiện theo quy định của Bộ Lao động - Thương binh và Xã hội.
```

### 9. `1005:11`: Luật 108-SL/L10 (1957-11-05), Điều 11

*Luật Công đoàn 1957 số 108-SL/L10*

- **Tiêu đề máy sinh:** Thuyên chuyển hoặc thôi việc ủy viên Công đoàn
- **Tóm tắt máy sinh:** Giám đốc xí nghiệp Nhà nước, cơ quan, trường học, chủ xí nghiệp tư bản tư doanh khi thuyên chuyển hoặc cho thôi việc một ủy viên trong Ban Chấp hành Công đoàn phải được sự thoả thuận của Ban Chấp hành Công đoàn cấp đó.

Nguyên văn:

```text
Điều 11.
Giám đốc xí nghiệp Nhà nước, cơ quan, trường học, chủ xí nghiệp tư bản tư doanh trong trường hợp thấy cần thiết thuyên chuyển hay cho thôi việc một uỷ viên trong Ban Chấp hành Công đoàn thì phải được sự thoả thuận của Ban Chấp hành Công đoàn cấp đó.
```

### 10. `6983:10`: Nghị định 152/1999/NĐ-CP (1999-09-20), Điều 10

*Nghị định số 152/1999/NĐ-CP Quy định việc người lao động và chuyên gia Việt Nam đi làm việc có thời hạn ở nước ngoài*

- **Tiêu đề máy sinh:** Quyền lợi và nghĩa vụ của người lao động đi làm việc ở nước ngoài
- **Tóm tắt máy sinh:** Điều 10 quy định quyền, lợi ích và nghĩa vụ của người lao động đi làm việc ở nước ngoài theo hợp đồng lao động cá nhân và theo hình thức quy định tại điểm a khoản 2 Điều 2.

Nguyên văn:

```text
Điều 10.
1.Người lao động đi làm việc ở nước ngoài theo hợp đồng lao động cá nhân ở nướcngoài có các quyền, lợi ích và nghĩa vụ quy định tại các khoản 2, 3, 4, 6 Điều8 và các khoản 1, 4, 5, 6, 7, 8, 9, 10 Điều 9 của Nghị định này; được quyềnmang ra nước ngoài hoặc đưa về nước những công cụ làm việc cần thiết của cánhân mà không phải chịu thuế.
2.Người lao động đi làm việc ở nước ngoài theo hình thức nói tại điểm a khoản 2Điều 2 có các quyền, lợi ích và nghĩa vụ quy định tại các khoản 1, 2, 3, 4, 6Điều 8 và các khoản 1, 4, 5, 6, 7, 8, 9, 10 Điều 9 của Nghị định này.
```

### 11. `10427:2`: Bộ luật Không số (1994-06-23), Điều 2

*Bộ luật Lao động số Không số*

- **Tiêu đề máy sinh:** Áp dụng Bộ Luật Lao động
- **Tóm tắt máy sinh:** Bộ Luật Lao động được áp dụng đối với mọi người lao động, tổ chức, cá nhân sử dụng lao động theo hợp đồng lao động thuộc các thành phần kinh tế và hình thức sở hữu. Luật cũng áp dụng đối với người học nghề, người giúp việc gia đình và một số loại lao động khác theo quy định của Bộ luật.

Nguyên văn:

```text
Điều 2.
Bộ Luật Lao động được áp dụng đối với mọi người lao động, mọi tổ chức, cá nhân sử dụng lao động theo hợp đồng lao động, thuộc các thành phần kinh tế, các hình thức sở hữu.
Bộ luật này cũng được áp dụng đối với người học nghề, người giúp việc gia đình và một số loại lao động khác được quy định tại Bộ luật này.
```

### 12. `10427:110`: Bộ luật Không số (1994-06-23), Điều 110

*Bộ luật Lao động số Không số*

- **Tiêu đề máy sinh:** Đào tạo lao động nữ, ưu đãi thuế doanh nghiệp sử dụng lao động nữ
- **Tóm tắt máy sinh:** Các cơ quan Nhà nước có trách nhiệm mở rộng nhiều loại hình đào tạo cho lao động nữ. Nhà nước có chính sách ưu đãi, xét giảm thuế đối với doanh nghiệp sử dụng nhiều lao động nữ.

Nguyên văn:

```text
Điều 110.
1- Các cơ quan Nhà nước có trách nhiệm mở rộng nhiều loại hình đào tạo thuận lợi cho lao động nữ để ngoài nghề đang làm người lao động nữ còn có thêm nghề dự phòng và để việc sử dụng lao động nữ được dễ dàng, phù hợp với đặc điểm về cơ thể, sinh lý và chức năng làm mẹ của phụ nữ.
2- Nhà nước có chính sách ưu đãi, xét giảm thuế đối với những doanh nghiệp sử dụng nhiều lao động nữ.
```

### 13. `11446:1`: Nghị định 370/HĐBT (1991-11-09), Điều 1

*Nghị định số 370/HĐBT Ban hành Quy chế về đưa người lao động Việt Nam đi làm việc có thời hạn ở nước ngoài*

- **Tiêu đề máy sinh:** Ban hành Quy chế đưa lao động Việt Nam đi làm việc có thời hạn ở nước ngoài
- **Tóm tắt máy sinh:** Quy chế về đưa người lao động Việt Nam đi làm việc có thời hạn ở nước ngoài được ban hành kèm theo Nghị định này.

Nguyên văn:

```text
Điều 1.
Nay ban hành Quy chế về đưa người lao động Việt nam đi làm việc có thời hạn ở nước ngoài kèm theo Nghị định này.
```

### 14. `107527:2`: Quyết định 950-TC/HCSN (1996-10-16), Điều 2

*Quyết định số 950-TC/HCSN về việc phân phối và sử dụng tiền lãi cho vay từ Quỹ quốc gia về giải quyết việc làm theo các dự án nhỏ*

- **Tiêu đề máy sinh:** Phân phối và quản lý phí quản lý theo dự án
- **Tóm tắt máy sinh:** Quy định nguyên tắc phân phối phí quản lý theo số vốn cho vay thuộc dự án được giao quản lý. Việc phân phối được thực hiện bởi Chủ tịch UBND tỉnh, thành phố hoặc Bộ Lao động Thương binh và Xã hội căn cứ vào số kinh phí được thông báo bởi Kho bạc Nhà nước.

Nguyên văn (cắt, đủ 1806 ký tự):

```text
Điều 2.
a) Việc phân phối phí quản lý cho đơn vị được hưởng thực hiện theo nguyên tắc tương ứng với số vốn cho vay thuộc dự án được giao quản lý trên địa bàn.
- Ở tỉnh, thành phố trực thuộc Trung ương căn cứ số kinh phí được hưởng do Kho bạc Nhà nước tỉnh, thành phố thông báo, Chủ tịch UBND tỉnh, thành phố ra quyết định phân phối cho các đơn vị được hưởng (bao gồm cả các dự án của các đoàn thể, tổ chức quần chúng, Bộ ngành triển khai trên địa bàn do cơ quan Trung ương các đoàn thể, tổ chức quần chúng, Bộ ngành ra quyết định cho vay) theo đề nghị của Sở Lao động Thương binh và Xã hội - Sở Tài chính vật giá - Sở Kế hoạch và Đầu tư.
- Ở Trung ương căn cứ vào số kinh phí thực chuyển về do Kho bạc Nhà nước Trung ương thông báo, Bộ Lao động Thương binh và Xã hội ra quyết định phân phối cho các đơn vị theo đề nghị của Ban Quản lý điều hành Quỹ quốc gia giải quyết việc làm thành lập theo Thông tư Liên Bộ số 10/TT-LB ngày 24/7/1992 của Liên Bộ Lao động Thương binh và Xã hội - Tài chính - Kế hoạch và Đầu tư.
b) Việc quản lý nguồn kinh phí được cấp từ số lãi thu được ở đơn vị thực hiện theo chế độ quy định như các nguồn kinh phí được cấp phát từ ngân sách nhà nước:
- Đối với kinh phí phân phối theo quyết định của Chủ tịch UBND tỉnh, thành phố, đơn vị quyết toán với Kho bạc Nhà nước (có sự tham gia của Sở Tài chính Vật giá). Kho bạc Nhà nước tổng hợp báo cáo về Bộ Tài chính qua Kho bạc Nhà nước Trung ương.
- Đối với kinh phí phân phối theo quyết định của Bộ Lao động Thương binh và Xã hội […]
```

### 15. `14840:60`: Nghị định 152/2006/NĐ-CP (2006-12-22), Điều 60

*Nghị định số 152/2006/NĐ-CP Hướng dẫn một số điều của Luật Bảo hiểm xã hội về bảo hiểm xã hội bắt buộc*

- **Tiêu đề máy sinh:** Hướng dẫn thực hiện nghị định
- **Tóm tắt máy sinh:** Bộ Lao động - Thương binh và Xã hội hướng dẫn thực hiện Nghị định này. Bộ Y tế hướng dẫn giám định mức suy giảm khả năng lao động của người lao động.

Nguyên văn:

```text
Điều 60.
1. Bộ Lao động - Thương binh và Xã hội chịu trách nhiệm hướng dẫn thực hiện Nghị định này.
2. Bộ Y tế chịu trách nhiệm hướng dẫn việc giám định mức suy giảm khả năng lao động của người lao động.
```

### 16. `70824:4`: Nghị quyết 93/2015/QH13 (2015-06-22), Điều 4

*Nghị quyết số 93/2015/QH13 Về việc thực hiện chính sách hưởng bảo hiểm xã hội một lần đối với người lao động*

- **Tiêu đề máy sinh:** Hiệu lực thi hành Nghị quyết
- **Tóm tắt máy sinh:** Nghị quyết có hiệu lực thi hành từ ngày 01 tháng 01 năm 2016. Nghị quyết được Quốc hội khóa XIII, kỳ họp thứ 9 thông qua ngày 22 tháng 6 năm 2015.

Nguyên văn:

```text
Điều 4.
Nghị quyết này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2016.
Nghị quyết này đã được Quốc hội nước Cộng hòa xã hội chủ nghĩa Việt Nam khóa XIII, kỳ họp thứ 9 thông qua ngày 22 tháng 6 năm 2015./.
CHỦ TỊCH QUỐC HỘI
(Đã ký)
Nguyễn Sinh Hùng
```

### 17. `26240:5`: Quyết định 471/QĐ-TTg (2011-03-30), Điều 5

*Quyết định số 471/QĐ-TTg Về trợ cấp khó khăn đối với cán bộ, công chức, viên chức, lực lượng vũ trang, người hưởng lương hưu có mức lương thấp, người hưởng trợ cấp ưu đãi người có công và hộ nghèo đời sống khó khăn*

- **Tiêu đề máy sinh:** Trợ cấp lao động từ quỹ tài chính doanh nghiệp
- **Tóm tắt máy sinh:** Doanh nghiệp nhà nước thực hiện trợ cấp khó khăn cho lao động từ quỹ tài chính hợp pháp. Khuyến khích doanh nghiệp ngoài nhà nước sử dụng quỹ tài chính hợp pháp để hỗ trợ người lao động. Khi quỹ không đủ, doanh nghiệp được hạch toán chi phí vào sản xuất kinh doanh.

Nguyên văn:

```text
Điều 5.
1. Các doanh nghiệp nhà nước thực hiện trợ cấp khó khăn cho các lao động từ các Quỹ tài chính hợp pháp của doanh nghiệp.
2. Khuyến khích các doanh nghiệp ngoài khu vực nhà nước được sử dụng các quỹ tài chính hợp pháp hỗ trợ để cho người lao động có thêm điều kiện cải thiện cuộc sống.
3. Các doanh nghiệp hỗ trợ cho người lao động mà nguồn từ các quỹ hợp pháp không đủ chi thì được hạch toán vào chi phí sản xuất kinh doanh của doanh nghiệp. Giao Bộ Tài chính hướng dẫn cụ thể.
```

### 18. `30339:2`: Thông tư 36/2012/TT-BLĐTBXH (2012-12-28), Điều 2

*Thông tư số 36/2012/TT-BLĐTBXH Ban hành bổ sung danh mục nghề, công việc nặng nhọc, độc hại, nguy hiểm và đặc biệt nặng nhọc, độc hại, nguy hiểm*

- **Tiêu đề máy sinh:** Trách nhiệm bảo đảm chế độ lao động
- **Tóm tắt máy sinh:** Người sử dụng lao động có trách nhiệm bảo đảm cho người lao động làm các nghề, công việc quy định được hưởng chế độ bảo hộ lao động, tiền lương và bảo hiểm xã hội. Người lao động làm các nghề, công việc theo các quyết định trước đây cũng được áp dụng các chế độ tương ứng.

Nguyên văn:

```text
Điều 2.
1. Người sử dụng lao động có trách nhiệm bảo đảm cho người lao động làm các nghề, công việc quy định tại Khoản 1 Điều 1, Khoản 2 Điều 2 của Thông tư này được hưởng chế độ bảo hộ lao động, tiền lương và bảo hiểm xã hội quy định tại Bộ luật Lao động, Luật sửa đổi, bổ sung một số điều của Bộ luật Lao động và các văn bản hướng dẫn thi hành.
2. Người lao động làm các nghề, công việc như các nghề, công việc ban hành tại Thông tư này và các Quyết định số 1453/LĐTBXH-QĐ ngày 13 tháng 10 năm 1995, Quyết định số 915/LĐTBXH-QĐ ngày 30 tháng 7 năm 1996, Quyết định số 1629/LĐTBXH-QĐ ngày 26 tháng 12 năm 1996, Quyết định số 190/1999/QĐ-BLĐTBXH ngày 03 tháng 3 năm 1999, Quyết định số 1580/2000/QĐ-BLĐTBXH ngày 26 tháng 12 năm 2000, Quyết định số 1152/2003/QĐ-BLĐTBXH ngày 18 tháng 9 năm 2003 của Bộ trưởng Bộ Lao động - Thương binh và Xã hội thì được áp dụng và được hưởng các chế độ về bảo hộ lao động, tiền lương và bảo hiểm xã hội như các nghề, công việc đã ban hành.
```

### 19. `26943:2`: Thông tư 133/2011/TT-BTC (2011-09-28), Điều 2

*Thông tư số 133/2011/TT-BTC Quy định về học phí sơ cấp nghề và dạy nghề thường xuyên đối với đào tạo thuyền viên, người lái phương tiện thuỷ nội địa, bổ túc nâng hạng thuyền trưởng, máy trưởng phương tiện thủy nội địa*

- **Tiêu đề máy sinh:** Hiệu lực và thay thế văn bản
- **Tóm tắt máy sinh:** Thông tư có hiệu lực từ 15/11/2011 và thay thế Quyết định số 77/2008/QĐ-BTC của Bộ Tài chính.

Nguyên văn:

```text
Điều 2
1. Thông tư này có hiệu lực thi hành kể từ ngày 15/11/2011.
2. Thông tư này thay thế Quyết định số 77/2008/QĐ-BTC ngày 15/9/2008 của Bộ trưởng Bộ Tài chính ban hành mức thu và chế độ quản lý, sử dụng học phí đào tạo, bồi dưỡng, cấp chứng chỉ nghiệp vụ đối với thuyền viên, người lái phương tiện đường thủy nội địa; học phí bổ túc nâng hạng thuyền trưởng, máy trưởng phương tiện thủy nội địa.
3. Trong quá trình triển khai thực hiện, nếu có vướng mắc, đề nghị các tổ chức, cá nhân phản ánh kịp thời về Bộ Tài chính để xem xét, hướng dẫn./.
```

### 20. `70824:3`: Nghị quyết 93/2015/QH13 (2015-06-22), Điều 3

*Nghị quyết số 93/2015/QH13 Về việc thực hiện chính sách hưởng bảo hiểm xã hội một lần đối với người lao động*

- **Tiêu đề máy sinh:** Giám sát thực hiện Nghị quyết
- **Tóm tắt máy sinh:** Các cơ quan, tổ chức được giao nhiệm vụ giám sát việc thực hiện Nghị quyết. Các tổ chức tham gia tuyên truyền, vận động và giám sát thực hiện Nghị quyết.

Nguyên văn:

```text
Điều 3.
1. Ủy ban thường vụ Quốc hội, Ủy ban về các vấn đề xã hội, Hội đồng dân tộc, các Ủy ban khác của Quốc hội, Đoàn đại biểu Quốc hội, đại biểu Quốc hội, Hội đồng nhân dân và đại biểu Hội đồng nhân dân các cấp trong phạm vi trách nhiệm của mình giám sát việc thực hiện Nghị quyết này.
2. Ủy ban trung ương Mặt trận Tổ quốc Việt Nam, Công đoàn, các tổ chức thành viên khác của Mặt trận, tổ chức đại diện người sử dụng lao động tham gia tuyên truyền, vận động thực hiện Luật bảo hiểm xã hội và giám sát việc thực hiện Nghị quyết này.
```
