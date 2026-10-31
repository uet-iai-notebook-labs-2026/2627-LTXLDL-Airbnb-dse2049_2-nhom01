# Sử dụng AI trong dự án

## N4 — Nhãn tay, baseline, LLM và evaluate

- **Công cụ:** Claude Code (Claude Opus 5.5), ngày 25/10/2026.
- **Phần AI hỗ trợ:** đọc hệ thống hiện có và file phân công; viết nháp `src/utils/text.py`, `src/baseline.py`, `src/llm.py`, `src/evaluate.py`, `prompts/review_extraction_v1.md`, `reports/labeling_guideline.md`, `src/manual_labels.py`, các file test N4 và khung `manual_labels.csv` / `manual_labels_overlap.csv` / `manual_labeling_sheet.xlsx`.
- **Phần AI không làm:** không gán nhãn tay; 100 nhãn trong `data/samples/manual_labels.csv` do các thành viên tự gán theo guideline.
- **Kiểm chứng:** chạy toàn bộ test (`unittest discover`), chạy baseline trên 1.000 review thật, đọc lại các dự đoán sai của baseline; tự kiểm tra công thức Accuracy / Macro F1 / Cohen's kappa bằng ví dụ tính tay trong `tests/test_evaluate.py`.
- **Thành viên chịu trách nhiệm hiểu và giải thích:** Phúc (N4).
