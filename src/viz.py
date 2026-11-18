"""N5 plots and Vietnamese PDF report, built only from persisted KPI artifacts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

from src.config import load_config
from src.paths import PATHS

BLUE, TEAL, ORANGE = '#234A74', '#168B86', '#D37F3F'


def save(fig, path):
    fig.savefig(path, dpi=180, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def pending(path, title, message):
    fig, ax = plt.subplots(figsize=(9, 3))
    ax.axis('off')
    ax.text(.5, .66, title, ha='center', fontsize=17, color=BLUE, weight='bold')
    ax.text(.5, .36, message, ha='center', fontsize=11, linespacing=1.7)
    save(fig, path)


def make_plots(paths, provenance):
    area = pd.read_csv(paths.kpi_file('by_area'))
    neighbourhood = pd.read_csv(paths.kpi_file('by_neighbourhood'))
    temporal = pd.read_csv(paths.kpi_file('by_snapshot'))
    monthly = pd.read_csv(paths.kpi_file('calendar_month'))
    llm = pd.read_csv(paths.kpi_file('llm_sentiment'))
    aspects = pd.read_csv(paths.kpi_file('llm_aspects'))
    spatial, time, lm = paths.spatial_figures_dir, paths.temporal_figures_dir, paths.llm_figures_dir
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False})
    # Assignment rectangles, not administrative districts; no geospatial API needed.
    areas_path = paths.root / provenance['config']['sampling']['analysis_areas_file']
    bounds = pd.read_csv(areas_path, dtype=str)
    fig, ax = plt.subplots(figsize=(9, 5))
    colors = plt.get_cmap('Set2')
    for i, row in bounds.iterrows():
        x0, y0, x1, y1 = [float(row[c].replace(',', '.')) for c in ['lon_min', 'lat_min', 'lon_max', 'lat_max']]
        ax.add_patch(Rectangle((x0, y0), x1-x0, y1-y0, facecolor=colors(i), alpha=.55, edgecolor='white'))
        ax.text((x0+x1)/2, (y0+y1)/2, row.analysis_area, ha='center', va='center', weight='bold')
    ax.set_xlim(min(float(v.replace(',', '.')) for v in bounds.lon_min), max(float(v.replace(',', '.')) for v in bounds.lon_max))
    ax.set_ylim(min(float(v.replace(',', '.')) for v in bounds.lat_min), max(float(v.replace(',', '.')) for v in bounds.lat_max))
    ax.set_aspect(1 / np.cos(np.deg2rad(41.9)))
    ax.set(xlabel='Kinh độ (°E)', ylabel='Vĩ độ (°N)', title='A01-A08: vùng chữ nhật do giảng viên cấp')
    save(fig, spatial / 'area_grid.png')
    fig, ax = plt.subplots(figsize=(9, 4))
    bars = ax.bar(area.analysis_area, area.price_median_eur, color=TEAL)
    ax.bar_label(bars, fmt='%.2f', padding=4)
    ax.set(ylabel='EUR/đêm', ylim=(0, area.price_median_eur.max()*1.2), title='K03 - Giá trung vị theo vùng, chỉ snapshot cuối')
    save(fig, spatial / 'price_by_area.png')
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bar(area.analysis_area, area.missing_price_pct, color=ORANGE)
    ax.set(ylabel='Tỷ lệ thiếu giá (%)', title='K04 - Chất lượng giá theo vùng, snapshot cuối')
    save(fig, spatial / 'missing_price_by_area.png')
    ordered = neighbourhood.sort_values('listing_count')
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.barh(ordered.neighbourhood_cleansed, ordered.listing_count, color=TEAL)
    ax.bar_label(bars, padding=4)
    ax.set(xlabel='Số listing trong mẫu', xlim=(0, ordered.listing_count.max()*1.13),
           title='K01 - Phân bố mẫu theo neighbourhood_cleansed, mốc cuối')
    save(fig, spatial / 'neighbourhood_supply.png')
    for col, name, title in [('zero_review_pct', 'zero_reviews', 'K05 - Listing chưa có review'),
                             ('unavailable_pct', 'unavailable', 'K07 - Ngày không còn trống trong lịch 365 ngày')]:
        fig, ax = plt.subplots(figsize=(9, 3.6))
        ax.plot(temporal.snapshot, temporal[col], marker='o', color=BLUE, linewidth=2)
        for i, value in enumerate(temporal[col]):
            ax.annotate(f'{value:.2f}%', (i, value), xytext=(0, 9), textcoords='offset points', ha='center')
        ax.margins(y=.3)
        ax.set(ylabel='%', title=title, xlabel='Snapshot (bốn lần chụp; đường nối chỉ hỗ trợ đọc)')
        save(fig, time / f'{name}.png')
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bar(monthly.month, monthly.unavailable_pct, color=TEAL)
    ax.tick_params(axis='x', rotation=45)
    ax.set(ylabel='Không còn trống (%)', title='K07 - Lịch tương lai nhìn từ snapshot cuối (tháng biên có thể thiếu ngày)')
    save(fig, time / 'calendar_month.png')
    if llm.empty:
        pending(lm / 'sentiment.png', 'K08 - Đang chờ N4', 'Chưa có llm_predictions.csv trong bản bàn giao.\nKhông có tỷ lệ cảm xúc LLM để công bố.')
        pending(lm / 'negative_aspects.png', 'Khía cạnh cần cải thiện - đang chờ N4', 'Sẽ tổng hợp negative_aspects từ các dự đoán status=ok.\nKhông dùng baseline thay cho LLM.')
    else:
        all_rows = llm[llm.analysis_area.eq('ALL')]
        fig, ax = plt.subplots(figsize=(9, 3.5))
        ax.bar(all_rows.sentiment, all_rows.share_pct, color=[TEAL, ORANGE, BLUE])
        ax.set(ylabel='% dự đoán hợp lệ', title=f'LLM sentiment - {provenance["llm_status"]}')
        save(fig, lm / 'sentiment.png')
        a = aspects[aspects.analysis_area.eq('ALL')].sort_values('negative_mention_pct', ascending=True)
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.barh(a.aspect, a.negative_mention_pct, color=ORANGE)
        ax.set(xlabel='% review dự đoán hợp lệ có nhắc tiêu cực', title=f'Negative aspects - {provenance["llm_status"]}')
        save(fig, lm / 'negative_aspects.png')


def make_report(paths, provenance):
    from reportlab.pdfgen import canvas
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, Table, TableStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.pagesizes import A4

    for name, filename in [('DV', 'DejaVuSans.ttf'), ('DV-Bold', 'DejaVuSans-Bold.ttf')]:
        pdfmetrics.registerFont(TTFont(name, str(paths.root / 'assets/fonts' / filename)))
    pdfmetrics.registerFontFamily('DV', normal='DV', bold='DV-Bold')
    summary = pd.read_csv(paths.kpi_file('summary'))
    area = pd.read_csv(paths.kpi_file('by_area'))
    neighbourhood = pd.read_csv(paths.kpi_file('by_neighbourhood'))
    temporal = pd.read_csv(paths.kpi_file('by_snapshot'))
    llm = pd.read_csv(paths.kpi_file('llm_sentiment'))
    last = provenance['latest_snapshot']
    preview = provenance['status'] != 'complete'
    evaluated = paths.evaluation_metrics_file.exists()
    report_status = 'CHỜ LLM' if preview else ('ĐÃ CÓ ĐÁNH GIÁ' if evaluated else 'CHỜ ĐÁNH GIÁ MÔ HÌNH')
    c = canvas.Canvas(str(paths.final_report_file), pagesize=A4, invariant=1)
    c.setTitle('Inside Airbnb Rome - Báo cáo N5')
    c.setAuthor('DSE2049_02-nhom01 | N5')
    W, H = A4
    style = ParagraphStyle('body', fontName='DV', fontSize=9.2, leading=14, textColor=colors.HexColor('#243346'))
    page_number = 0

    def page(title, subtitle):
        nonlocal page_number
        if page_number:
            c.showPage()
        page_number += 1
        c.setFillColor(colors.HexColor(BLUE)); c.rect(0, H-100, W, 100, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont('DV-Bold', 19); c.drawString(36, H-48, title)
        c.setFont('DV', 8.5); c.drawString(36, H-73, subtitle)
        c.setFillColor(colors.HexColor('#64748B')); c.setFont('DV', 7)
        c.drawString(36, 24, f'DSE2049_02-nhom01 | Rome | EUR | {report_status}')
        c.drawRightString(W-36, 24, f'{page_number} / 8')

    def text(value, y, size=9.2):
        s = ParagraphStyle('local', parent=style, fontSize=size, leading=size*1.5)
        p = Paragraph(value, s); _, height = p.wrap(W-72, H)
        if y-height < 43:
            raise ValueError(f'Report text overflow on page {page_number}')
        p.drawOn(c, 36, y-height)
        return y-height-10

    def table(rows, widths, y, size=8):
        s = ParagraphStyle('cell', parent=style, fontSize=size, leading=size*1.4)
        cells = [[Paragraph(escape(str(cell)), s) for cell in row] for row in rows]
        t = Table(cells, colWidths=widths)
        t.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#E8EFF6')),
                               ('GRID',(0,0),(-1,-1),.3,colors.HexColor('#CFD8E3')),
                               ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),
                               ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
        _, h = t.wrap(W-72, H)
        if y-h < 43:
            raise ValueError(f'Report table overflow on page {page_number}: {y-h}')
        t.drawOn(c, 36, y-h)
        return y-h-12

    def picture(path, top, height):
        image = ImageReader(str(path)); iw, ih = image.getSize()
        width = min(W-72, height*iw/ih)
        height = width*ih/iw
        c.drawImage(image, (W-width)/2, top-height, width=width, height=height, mask='auto')
        return top-height-12

    page('ROME / KPI & phân tích', '01 - Phạm vi, trạng thái bàn giao và kết quả chính')
    y = text('<b>Câu hỏi trung tâm đề xuất:</b> Trong mẫu listing Rome được cấp, các vùng khác nhau thế nào về giá, khả năng cung ứng và trải nghiệm khách, và đâu là điểm cần ưu tiên cải thiện?', H-122)
    y = text('<b>Người dùng báo cáo đề xuất:</b> đơn vị vận hành lưu trú ngắn hạn tại Rome. Đây là giả định biên tập của N5, cần nhóm xác nhận. Các kết quả chỉ mô tả tập ID được cấp, không đại diện toàn bộ Rome và không chứng minh quan hệ nhân quả.', y)
    y = text(f'<b>Dữ liệu:</b> 4 snapshot từ {temporal.snapshot.iloc[0]} đến {last}; mỗi snapshot có 1.000 listing và 365.000 dòng calendar. Dùng QA của N3. Giá chỉ phân tích ở snapshot cuối; không tạo chuỗi thời gian giá.', y)
    names = ['Số listing', 'Tỷ lệ nguyên căn', 'Giá trung vị', 'Thiếu giá', 'Listing chưa có review', 'Số đêm tối thiểu trung vị', 'Ngày không còn trống', 'Review tiêu cực (LLM)']
    rows = [['KPI', 'Giá trị mốc cuối', 'Mẫu số / trạng thái']]
    for (_, row), name in zip(summary.iterrows(), names):
        value = ('Chờ N4' if row.kpi_id == 'K08' else 'Không đủ dữ liệu') if pd.isna(row.value) else f'{row.value:,.2f} {row.unit}'
        rows.append([name, value, f'{int(row.denominator):,} / {row.status}'])
    y = table(rows, [190, 145, W-72-335], y)
    text('<b>Trạng thái:</b> K01-K07 đã tính được; K08 chờ dự đoán LLM. Nhóm cần bàn giao nhãn tay đã duyệt và kết quả đánh giá. Đây là báo cáo phần N5 xem trước, chưa phải bản nộp cuối của toàn nhóm.' if preview else ('<b>Trạng thái:</b> đã tổng hợp đủ dự đoán LLM và có kết quả đánh giá trên nhãn tay. Xem trang 7 để đọc Accuracy, Macro F1 và đồng thuận.' if evaluated else '<b>Trạng thái:</b> đã tổng hợp đủ dự đoán LLM. Đang chờ đánh giá trên nhãn tay.'), y)

    page('Đặc tả tám KPI', '02 - Công thức, grain, nguồn và chính sách missing / outlier')
    definitions = [
        ['K01', 'Số listing duy nhất', 'Listing / snapshot / vùng', 'listings QA; thiếu hoặc trùng ID: dừng'],
        ['K02', '100 × số Entire home/apt / số listing', '%, snapshot / vùng', 'listings QA; giữ danh mục đã QA'],
        ['K03', 'Median(price hợp lệ), EUR/đêm', 'Vùng, chỉ mốc cuối', 'Bỏ NaN, giá ≤ 0 và flag_price_outlier; không điền giá'],
        ['K04', '100 × số price thiếu / số listing', '%, vùng, chỉ mốc cuối', 'Giữ 20 giá thiếu; outlier báo riêng, không cộng vào missing'],
        ['K05', '100 × số number_of_reviews=0 / số biết review count', '%, snapshot / vùng', 'Không coi NaN là 0; ghi mẫu số'],
        ['K06', 'Median(minimum_nights hợp lệ)', 'Đêm, snapshot / vùng', 'Chỉ 1..qa.minimum_nights_max; bỏ NaN và giá trị ngoài khoảng'],
        ['K07', '100 × ngày available=False / số ngày hợp lệ', '%, snapshot / vùng / tháng lịch', 'Calendar QA; [snapshot, snapshot+365 ngày); bỏ ngày/trạng thái lỗi'],
        ['K08', '100 × số negative / số dự đoán status=ok', '%, review / vùng / toàn mẫu LLM', 'Đúng cờ Mẫu LLM; nối listing_id với vùng; lỗi không tính mẫu số, báo coverage'],
    ]
    y = table([['Mã', 'Công thức / đơn vị', 'Grain', 'Nguồn / chính sách']] + definitions,
              [35, 173, 118, W-72-326], H-122, size=7.7)
    y = text('<b>Mục đích sử dụng:</b> K01-K02 mô tả cấu trúc nguồn cung; K03 so sánh mức giá; K04 theo dõi chất lượng dữ liệu; K05 mô tả độ phủ review; K06 hỗ trợ chính sách lưu trú; K07 mô tả khả dụng; K08 hỗ trợ ưu tiên trải nghiệm khách.', y)
    text('<b>Bổ sung từ K08:</b> tỷ lệ nhắc tiêu cực từng khía cạnh = số review hợp lệ nhắc khía cạnh đó / số review hợp lệ. Một review có thể nhắc nhiều khía cạnh nên tổng các tỷ lệ không nhất thiết bằng 100%. Không diễn giải là tỷ lệ toàn bộ khách không hài lòng.', y)

    page('Khác biệt giữa các vùng', '03 - Q1: Cấu trúc mẫu và giá theo vùng ra sao?')
    y = picture(paths.spatial_figures_dir / 'area_grid.png', H-116, 228)
    y = picture(paths.spatial_figures_dir / 'price_by_area.png', y, 217)
    highest = area.loc[area.price_median_eur.idxmax()]; lowest = area.loc[area.price_median_eur.idxmin()]
    y = text(f'<b>Q1:</b> {highest.analysis_area} có giá trung vị cao nhất ({highest.price_median_eur:.2f} EUR/đêm), {lowest.analysis_area} thấp nhất ({lowest.price_median_eur:.2f} EUR/đêm). Mỗi vùng có {area.listing_count.min()}-{area.listing_count.max()} listing. Đây là so sánh thô; khác biệt loại phòng, sức chứa và vị trí có thể ảnh hưởng kết quả.', y)
    text('Nguồn hình: kpi_by_area.csv (K01, K03) và analysis_areas.csv. A01-A08 là ô phân tích, không đồng nhất với tên quận hành chính. Không cần GeoJSON để vẽ sơ đồ ô được cấp.', y, 8.3)

    page('Khu vực hành chính', '04 - Bổ sung Q1: Phân bố mẫu theo neighbourhood_cleansed')
    y = picture(paths.spatial_figures_dir / 'neighbourhood_supply.png', H-116, 320)
    top = neighbourhood.sort_values('listing_count', ascending=False).head(6)
    rows = [['Neighbourhood', 'Số listing', 'Giá hợp lệ', 'Median EUR/đêm']]
    rows += [[r.neighbourhood_cleansed, int(r.listing_count), int(r.price_valid_count),
              f'{r.price_median_eur:.2f}' if pd.notna(r.price_median_eur) else 'Thiếu'] for r in top.itertuples()]
    y = table(rows, [222, 80, 90, W-72-392], y, size=7.7)
    biggest = top.iloc[0]
    y = text(f'Mẫu mốc cuối gồm {len(neighbourhood)} neighbourhood. {escape(str(biggest.neighbourhood_cleansed))} có {int(biggest.listing_count)}/{int(neighbourhood.listing_count.sum())} listing. Quy mô mẫu giữa các khu vực rất khác nhau; số listing trong mẫu không phải thị phần toàn thành phố.', y)
    text('Nguồn: kpi_by_neighbourhood.csv, tính sau QA. Giá chỉ ở snapshot cuối; bảng giữ mẫu số giá hợp lệ, số thiếu và số bị loại. Không thay neighbourhood bằng ô A01-A08; đây là hai cách phân nhóm khác nhau.', y, 8.3)

    page('Bốn lần chụp dữ liệu', '05 - Q2: Chỉ số không dùng giá thay đổi thế nào?')
    y = picture(paths.temporal_figures_dir / 'zero_reviews.png', H-116, 220)
    y = picture(paths.temporal_figures_dir / 'unavailable.png', y, 220)
    zeros = ', '.join(str(int(v)) for v in temporal.zero_review_count)
    y = text(f'<b>Q2:</b> Số listing chưa có review lần lượt là {zeros}; tỷ lệ từ {temporal.zero_review_pct.iloc[0]:.1f}% xuống {temporal.zero_review_pct.iloc[-1]:.1f}%. Tỷ lệ ngày không còn trống là ' + ', '.join(f'{v:.2f}%' for v in temporal.unavailable_pct) + '.', y)
    text('<b>Giới hạn:</b> lịch ở mỗi snapshot nhìn về một cửa sổ tương lai khác nhau. Đây không phải chuỗi lượt đặt phòng thực tế. Trạng thái unavailable có thể do đã đặt, chủ nhà khóa lịch hoặc nguyên nhân khác. Không suy ra doanh thu hay công suất phòng. Nguồn: kpi_by_snapshot.csv (K05, K07).', y, 8.6)

    page('Khả dụng và chất lượng giá', '06 - Q3: Những giới hạn dữ liệu nào ảnh hưởng diễn giải?')
    y = picture(paths.temporal_figures_dir / 'calendar_month.png', H-116, 205)
    y = picture(paths.spatial_figures_dir / 'missing_price_by_area.png', y, 183)
    latest_area = area.sum(numeric_only=True)
    y = text(f'<b>Q3:</b> Mốc cuối có {int(latest_area.missing_price_count)} giá thiếu và {int(latest_area.price_excluded_outlier_count)} giá bị QA gắn cờ ngoại lai, để lại {int(latest_area.price_valid_count)} giá tính trung vị. Giá thiếu không được điền 0 hay thay bằng trung vị. Chính sách loại ngoại lai và số quan sát hợp lệ đều nằm trong kpi_by_area.csv.', y)
    y = text(f'Calendar mốc cuối giữ {int(temporal.calendar_valid_days.iloc[-1]):,} ngày hợp lệ, loại {int(temporal.calendar_excluded_days.iloc[-1]):,} dòng ngoài cửa sổ 365 ngày hoặc lỗi ngày/trạng thái. Các tháng đầu/cuối không nhất thiết đủ tháng; tỷ lệ có mẫu số riêng trong kpi_calendar_month.csv.', y)
    text('Các so sánh ở đây là mô tả mẫu. Không kết luận “giá cao vì nhiều đặt phòng” hoặc “review âm làm giá giảm”. Nguồn: kpi_calendar_month.csv (K07), kpi_by_area.csv (K04) và báo cáo QA của N3.', y, 8.3)

    page('Trải nghiệm khách và LLM', '07 - Q4: Có thể kết luận gì từ review và chất lượng mô hình?')
    y = picture(paths.llm_figures_dir / 'sentiment.png', H-116, 170)
    y = picture(paths.llm_figures_dir / 'negative_aspects.png', y, 190)
    if llm.empty:
        y = text('<b>Q4:</b> Chưa có llm_predictions.csv trên nền repo đã kiểm tra, nên chưa thể công bố tỷ lệ review tiêu cực hoặc khía cạnh phàn nàn nổi bật. Không suy ra toàn bộ tiến độ trên máy riêng của N4 từ những file chưa xuất hiện trong repo.', y)
    else:
        overall = llm[llm.analysis_area.eq('ALL')]
        neg = overall[overall.sentiment.eq('negative')].iloc[0]
        y = text(f'<b>Q4:</b> Có {int(neg.valid_predictions)} dự đoán LLM hợp lệ trên {int(neg.expected_reviews)} review được cấp; coverage={neg.coverage_pct:.2f}%, negative={neg.share_pct:.2f}%. Trạng thái tổng hợp: {provenance["llm_status"]}. Chỉ công bố kết quả cùng coverage và chất lượng đánh giá nhãn tay.', y)
    if paths.manual_labels_file.exists():
        labels = pd.read_csv(paths.manual_labels_file, dtype=str, keep_default_na=False)
        labelled = int(labels.sentiment.isin(['positive', 'mixed', 'negative']).sum())
        y = text(f'<b>Nhãn chính:</b> {labelled}/{len(labels)} dòng có sentiment hợp lệ. So sánh nhãn chính hiện hành với nhãn gán chồng độc lập ban đầu.', y, 8.6)
    if paths.evaluation_metrics_file.exists():
        evaluation = pd.read_csv(paths.evaluation_metrics_file)
        score_rows = evaluation[evaluation.metric.isin(['accuracy', 'macro_f1'])]
        scores = score_rows.pivot(index='method', columns='metric', values='value')
        model_results = '. '.join(
            f'{escape(method)}: Accuracy {row.accuracy:.1%}, Macro F1 {row.macro_f1:.3f}'
            for method, row in scores.iterrows()
        )
        y = text('<b>Đánh giá mô hình:</b> ' + model_results + '. Nguồn: evaluation_metrics.csv.', y, 8.3)
        support = evaluation[evaluation.method.eq('llm') & evaluation.metric.eq('support')]
        if not support.empty:
            counts = ', '.join(f'{escape(row.label)}: {int(row.value)}' for row in support.itertuples())
            absent = support.loc[support.value.eq(0), 'label'].tolist()
            limit = ' Chưa thể đánh giá khả năng nhận diện lớp ' + escape(', '.join(absent)) + ' từ mẫu này.' if absent else ''
            y = text(f'<b>Số nhãn chính theo lớp:</b> {counts}. Macro F1 được tính trên cả ba lớp theo mã đánh giá.{limit}', y, 8.3)
        agreement = evaluation[evaluation.method.eq('annotator_agreement')].set_index('metric').value
        if not agreement.empty:
            total = int(agreement['n_overlap'])
            matched = round(total * agreement['observed_agreement'])
            y = text(f'<b>Khớp với nhãn gán chồng:</b> {matched}/{total} ({agreement["observed_agreement"]:.1%}). Cohen’s kappa = {agreement["cohen_kappa"]:.3f}.', y, 8.3)
    else:
        y = text('<b>Đánh giá mô hình:</b> chưa có evaluation_metrics.csv trên nền repo; chưa công bố Accuracy/F1. N4 cần xuất nhãn đã duyệt và bàn giao kết quả đánh giá, cache cùng phân tích lỗi.', y, 8.3)
    if preview:
        text('Ở chế độ xem trước, K08 để trống khi thiếu dự đoán. Xem coverage trước khi dùng kết quả LLM.', y, 8.3)

    page('Bàn giao và tái lập', '08 - Q5: Có thể sử dụng kết quả ra sao và còn chờ gì?')
    y = text(f'<b>Q5:</b> Có thể dùng K01-K07 mô tả mẫu, so sánh giá ở mốc cuối và theo dõi khả dụng. {highest.analysis_area} có giá trung vị cao nhất trong mẫu; cần kiểm soát loại phòng, sức chứa và vị trí trước khi khuyến nghị định giá. K08 mô tả tỷ lệ mô hình dự đoán negative trong mẫu. Đọc cùng độ phủ và số nhãn theo lớp ở trang 7 trước khi dùng cho quyết định vận hành.', H-122)
    rows = [['Đầu việc', 'Trạng thái / bằng chứng'],
            ['N5 KPI và hình', '7 CSV KPI; 9 hình tự sinh; provenance JSON; giao diện run(config, paths)'],
            ['N5 kiểm tra', 'test_kpi.py: mẫu số, missing, ngoại lai, ID, coverage LLM; test_pipeline_outputs.py: artifact và số liệu thật'],
            ['Đánh giá N4', ('Xem evaluation_metrics.csv và llm_error_analysis.csv.' if evaluated else 'Chờ nhãn chính và kết quả đánh giá.') + ' Trạng thái LLM: ' + provenance['llm_status']],
            ['Nguồn KPI', 'K01-K07 từ QA; K08 từ LLM lưu sẵn. Công thức và phạm vi kiểm tra được ghi trong reports/KPI_SPEC.md và reports/n5_provenance.json.'],
            ['Cần kiểm tra trước nộp', 'Chạy pipeline từ clone sạch, dùng cache không cần API key; kiểm tra báo cáo toàn nhóm tối đa 10 trang.'],
            ['Phạm vi', 'Báo cáo phần N5; bên đặt hàng và câu hỏi còn cần nhóm thống nhất.'],
            ['Nguồn yêu cầu', 'Trang đề bài môn học; configs/rome.yaml; ghi chú bàn giao N4 và QA N3'],
    ]
    y = table(rows, [135, W-72-135], y)
    y = text('<b>Chạy N5 từ QA và LLM đã lưu:</b><br/>python run_n5.py<br/><b>Xem trước khi thiếu LLM:</b> thêm --allow-missing-llm<br/><b>Kiểm tra:</b> python -m unittest tests.test_kpi tests.test_pipeline_outputs -v', y, 8.4)
    y = text('<b>Truy vết:</b> Số liệu lấy từ kpi_*.csv, ranh giới ô từ analysis_areas.csv. n5_provenance.json ghi hash đầu vào, bảng KPI và mã N5. Đây là chạy riêng N5 từ QA, chưa thay thế kiểm thử toàn pipeline từ raw của nhóm.', y, 8.4)
    text('<b>Nguồn:</b> Inside Airbnb (CC BY 4.0), bốn snapshot ghi ở trang 1. Yêu cầu môn học: courses.iaidev.com/programming-for-data-processing/2627-1/projects/project_airbnb.html. Câu hỏi Q1-Q5 và bên đặt hàng trong bản này là đề xuất cần nhóm thống nhất. Có hỗ trợ ChatGPT/Codex; xem AI_USAGE.md.', y, 7.9)
    c.save()


def run(config, paths):
    provenance = json.loads((paths.reports_dir / 'n5_provenance.json').read_text(encoding='utf-8'))
    if provenance['config'] != config:
        raise ValueError('Config differs from KPI provenance: run src.kpi again')
    # Prevent changed inputs from being silently combined with stale KPI tables.
    import hashlib
    for item in provenance['inputs'] + provenance['outputs'] + provenance.get('sources', []):
        p = paths.root / item['path']
        if hashlib.sha256(p.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError(f'Input changed after KPI generation: {item["path"]}')
    make_plots(paths, provenance)
    make_report(paths, provenance)
    print(f'N5 figures/report generated: {provenance["status"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='configs/rome.yaml')
    args = parser.parse_args()
    run(load_config(args.config), PATHS)


if __name__ == '__main__':
    main()
