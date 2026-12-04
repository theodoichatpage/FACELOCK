# FACELOCK – NKQT AI Production Studio

Kho này bắt đầu với bộ kiểm chứng FACELOCK Strict trên GPU Cloud. Trang vận hành hai tab và môi trường production chỉ được nghiệm thu sau khi có kết quả GPU thật.

Kho GitHub công khai chứa mã nguồn và tài liệu kỹ thuật. Ảnh, dữ liệu nhân sự, template nội bộ và thông tin xác thực được giữ trong các dịch vụ riêng tư dành cho dự án.

## Bộ kiểm chứng

- Workflow gọi trực tiếp các node chính thức của ComfyUI và CropAndStitch. Hai commit nguồn được cố định trong [upstream.lock](poc/upstream.lock). Cả hai dự án ghi giấy phép GPL-3.0. Giữ các thông báo giấy phép và kiểm tra nghĩa vụ cung cấp mã nguồn tương ứng trước khi phân phối image.
- Checkpoint ứng viên là SDXL Base 1.0 từ Stability AI, theo [CreativeML Open RAIL++-M](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md). [checkpoint.lock](poc/checkpoint.lock) ghi revision và SHA-256. Chất lượng trang phục, tư thế và nền còn phải đo. Thư viện điều khiển tư thế, phân vùng và thay trang phục sẽ cần đánh giá theo đầu ra thật.
- PoC dùng hai mask PNG trắng đen cùng kích thước ảnh đã đọc hướng EXIF. Mask bảo vệ đánh dấu phần mặt cần giữ. Mask chỉnh sửa đánh dấu phần trang phục, thân người hoặc nền được phép thay đổi. Hai vùng không chồng lên nhau.
- Sau khi node Stitch hoàn thành, worker ghép lại vùng bảo vệ từ RGB của ảnh nguồn. Bộ QA đọc lại PNG thành phẩm rồi đếm pixel sai khác và độ lệch lớn nhất trên từng kênh RGB. Lưu kết quả dưới trạng thái cần xem xét để người duyệt kiểm tra áo, tóc, cổ, vai, tư thế và nền.
- Ảnh mặt được bảo vệ tại cùng tọa độ và kích thước của ảnh đầu vào đã chỉnh hướng. Thay góc mặt, biểu cảm hoặc đổi kích thước ảnh Strict sẽ cần quy trình riêng.

## Chạy trên Cloud

1. Trong GitHub Actions, chạy workflow build image khi đã xác nhận quyền xuất bản gói riêng tư và hạn mức build. Cài đặt package GHCR ở chế độ riêng tư và cấp quyền đọc image trong giao diện RunPod. Dùng digest Docker đã xuất bản để cấu hình endpoint và rollback.
2. Chuẩn bị checkpoint đã xác minh trên volume cloud riêng, cùng vùng với worker. Đặt `FACELOCK_CHECKPOINT` là đường dẫn tuyệt đối và `FACELOCK_CHECKPOINT_SHA256` là hash trong lockfile. Client chỉ gọi endpoint Serverless có xác thực. ComfyUI chạy trên loopback bên trong worker.
3. Với ngân sách đã duyệt, cấu hình một worker tối đa, số worker tối thiểu bằng 0, không tự thử lại ở lượt đầu. Đặt timeout hạ tầng dài hơn timeout inference 600 giây của worker. Đo thời gian tính phí từ RunPod, ghi riêng thời gian trong handler và phí volume.
4. Gửi job từ môi trường cloud. Input gồm `case` (`clothes`, `body_pose` hoặc `background`), `prompt`, `seed`, `original`, `protected_mask`, `edit_mask`. Ba trường ảnh là chuỗi base64 thuần với tổng tối đa 6.000.000 ký tự. Ảnh thử tối đa 1.048.576 pixel và cạnh tối đa 1.280 px. Kết quả chứa PNG dạng base64, checksum, số pixel, thời gian và trạng thái rà soát.
5. Chạy tối thiểu một ca thay áo và một ca đổi tư thế thân người, ghi GPU, phiên bản nguồn, checkpoint hash, seed, input, output, số pixel bảo vệ và số pixel đổi. Xác nhận thủ công vùng mask bao phủ đủ mặt, tư thế đáp ứng yêu cầu, tỷ lệ cơ thể hợp lý và không thấy lỗi ráp tóc/cổ/vai. Tái lập với ảnh và tư thế khác trước khi mở rộng. Ảnh thật chỉ đưa lên hạ tầng sau khi được cấp quyền xử lý và kiểm tra chính sách lưu dữ liệu của nhà cung cấp. Input dạng base64 của PoC không phải thiết kế vận chuyển dữ liệu nhân sự trong production.

## Lộ trình vận hành

- Vercel triển khai Next.js từ GitHub qua staging rồi production. Chọn gói phù hợp hoạt động doanh nghiệp. Supabase quản lý Auth, RLS, Storage riêng tư, nhân sự, template, hàng đợi, kết quả QA và chi phí theo dự án.
- Lưu mã tác vụ, phiên bản nguồn và mã yêu cầu GPU trong cơ sở dữ liệu. Điều phối từ máy chủ theo giới hạn ngân sách và số worker. Cho phép tiếp tục xem trạng thái sau khi đăng nhập lại. Chạy lại phải theo khóa chống trùng và hạn mức số lần thử.
- Tab chân dung xuất PNG đã qua QA theo mã nhân viên. Tab poster ghép template NKQT với nội dung tiếng Việt, nhập lô JSON/CSV/Excel từ ChatGPT Business theo mã nhân viên và xuất ảnh sau kiểm tra bố cục. Phương án nhập lô không cần OpenAI API.
- Dự toán pilot tính bằng số giây tính phí × đơn giá GPU thực tế trên dashboard, cộng chi phí volume và lưu trữ. Khi đo, ghi riêng thời gian cold start, chạy job và chờ tắt. Chi phí cố định Vercel/Supabase hạch toán riêng. Chưa có số đo thực tế.

## Kiểm thử hiện tại

`python -m unittest discover -s poc -v` chạy kiểm thử CPU cho hợp đồng workflow và QA pixel. Workflow CI cũng kiểm tra cú pháp Python. Các kiểm thử này dùng ảnh kỹ thuật đơn giản để đo hành vi QA. Nghiệm thu GPU, bộ kiểm thử gốc CropAndStitch, dựng image, licensing production, xác thực RunPod, Vercel và Supabase vẫn chờ thực hiện trên hạ tầng đích.
