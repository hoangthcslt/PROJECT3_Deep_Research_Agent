"""
Playwright End-to-End Tests for Mowsis Deep Research Agent (W5-8).

Exercises the real React + Vite UI against the real FastAPI + LangGraph + WebSocket
backend wired with deterministic FakeLLM doubles (`scripts/run_demo_backend.py`):
1. Happy path: Input validation -> HITL 1 (plan modify) -> HITL 2 (source curation)
   -> HITL 3 (report approval) -> ReportView (TOC, Citation Popover, .md/.pdf/.bib exports)
   -> KnowledgeGraph (canvas, filters, search).
2. Cancel flow: Cancel at HITL 1 modal (`Hủy`) and cancel at HITL 2 modal (`Hủy phiên`),
   verifying `CANCELLED` state on both UI and REST API.
3. Rewrite flow: HITL 3 rewrite validation -> Rewrite #1 -> Rewrite #2 -> max rewrite limit
   (2/2 disables button) -> final approval -> published report contains revised content.
4. Reload resilience: Browser refresh while paused at HITL 1 restores modal & state cleanly.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from conftest import E2EServers
    from playwright.sync_api import Page


def _start_session_from_home(page: Page, frontend_url: str, topic: str) -> str:
    """Fill Screen 1 form, submit, and return the created session_id from the URL."""
    page.goto(frontend_url, wait_until="domcontentloaded")
    page.locator("#research-question").fill(topic)
    page.get_by_role("button", name="Bắt đầu nghiên cứu").click()
    page.wait_for_url(re.compile(r".*/research/[0-9a-f-]+$"))
    match = re.search(r"/research/([0-9a-f-]+)$", page.url)
    assert match is not None, f"Expected session URL, got: {page.url}"
    return match.group(1)


def test_e2e_happy_path_full_workflow(page: Page, e2e_servers: E2EServers) -> None:
    """Full 4-screen flow: Input -> HITL 1 (modify) -> HITL 2 -> HITL 3 -> Report + Export -> Graph."""
    from playwright.sync_api import expect

    # ── Screen 1: Validation & Start ──
    page.goto(e2e_servers.frontend_url, wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Nghiên cứu mới")).to_be_visible()

    # Empty submit triggers inline validation error
    page.get_by_role("button", name="Bắt đầu nghiên cứu").click()
    expect(page.locator(".error-message")).to_contain_text("không được để trống")

    # Fill valid research parameters (year range lives inside collapsible Advanced Options)
    topic = "So sánh kiến trúc LangGraph, CrewAI và AutoGen trong hệ thống Multi-Agent"
    page.locator("#research-question").fill(topic)
    page.get_by_role("button", name=re.compile("Standard")).click()
    page.get_by_role("button", name=re.compile("Tùy chọn nâng cao")).click()
    page.get_by_label("Từ năm").fill("2023")
    page.get_by_label("Đến năm").fill("2026")
    page.get_by_role("button", name="Bắt đầu nghiên cứu").click()

    page.wait_for_url(re.compile(r".*/research/[0-9a-f-]+$"))
    session_id = page.url.rsplit("/", 1)[-1]

    # ── Screen 2: HITL 1 (Plan Approval & Edit) ──
    hitl1 = page.get_by_role("dialog", name="Phê duyệt kế hoạch nghiên cứu")
    expect(hitl1).to_be_visible()
    plan_inputs = hitl1.locator(".plan-editor-row input[type='text']")
    expect(plan_inputs).to_have_count(3)

    # Modify the first sub-question and save
    plan_inputs.nth(0).fill("Stateful cyclic graph orchestration and durable checkpointing in LangGraph")
    hitl1.get_by_role("button", name=re.compile("Lưu chỉnh sửa")).click()
    expect(hitl1).to_be_hidden()

    # ── Screen 2: HITL 2 (Source Curation) ──
    hitl2 = page.get_by_role("dialog", name="Tuyển chọn nguồn tài liệu")
    expect(hitl2).to_be_visible()
    checkboxes = hitl2.locator("input[type='checkbox']")
    expect(checkboxes).to_have_count(3)
    expect(hitl2).to_contain_text("3 / 3 nguồn")

    # Toggle one source off and verify counter updates, then select all again
    checkboxes.nth(2).uncheck()
    expect(hitl2).to_contain_text("2 / 3 nguồn")
    hitl2.get_by_role("button", name="Chọn tất cả", exact=True).click()
    expect(hitl2).to_contain_text("3 / 3 nguồn")

    hitl2.get_by_role("button", name=re.compile("Xác nhận đọc sâu")).click()
    expect(hitl2).to_be_hidden()

    # ── Screen 2: HITL 3 (Report Review) ──
    hitl3 = page.get_by_role("dialog", name="Duyệt báo cáo nháp")
    expect(hitl3).to_be_visible()
    expect(hitl3).to_contain_text("Lượt viết lại: 0 / 2")
    expect(hitl3.locator(".draft-preview-box")).to_contain_text("Tóm tắt Điều hành")
    expect(hitl3.locator(".draft-preview-box table")).to_be_visible()

    hitl3.get_by_role("button", name=re.compile("Phê duyệt & Xuất bản")).click()
    expect(hitl3).to_be_hidden()

    # Verify terminal COMPLETED state & budget/coverage telemetry
    expect(page.locator(".status-pill")).to_have_attribute("data-status", "COMPLETED")
    expect(page.locator(".status-pill")).to_have_text("Hoàn tất")
    expect(page.locator(".success-banner")).to_be_visible()
    expect(page.locator(".budget-panel")).to_contain_text(re.compile(r"[1-9][\d,]* / 150,000 tokens"))
    expect(page.locator(".status-meta-row")).to_contain_text("Độ phủ: 88%")

    # ── Screen 3: ReportView, Citation Popover & Exports ──
    page.get_by_role("button", name=re.compile("Mở báo cáo chi tiết")).click()
    page.wait_for_url(f"**/report/{session_id}")

    expect(page.locator("article.markdown-body h1")).to_contain_text("Multi-Agent")
    expect(page.locator(".report-toc a.toc-item")).to_have_count(6)  # H1 + 5 sections

    # Interactive citation pill (superscript chip) opens source inspector with metadata/DOI
    ref1_pill = page.locator("article.markdown-body button.citation-pill[data-ref-id='REF_1']").first
    expect(ref1_pill).to_be_visible()
    ref1_pill.click()

    popover = page.get_by_role("region", name="Thông tin nguồn trích dẫn")
    expect(popover).to_be_visible()
    expect(popover).to_contain_text("Stateful Cyclic Graphs for Production LLM Agents")
    expect(popover).to_contain_text("10.48550/arXiv.2405.12345")
    popover.get_by_role("button", name="Đóng popover trích dẫn").click()
    expect(popover).to_be_hidden()

    # Verify .md, .pdf, .bib downloads via Export dropdown
    with page.expect_download() as md_dl_info:
        page.get_by_role("button", name="Xuất", exact=True).click()
        page.get_by_role("menuitem", name="Markdown (.md)").click()
    md_dl = md_dl_info.value
    assert md_dl.suggested_filename.endswith(".md")
    md_path = md_dl.path()
    assert md_path is not None
    md_text = Path(md_path).read_text(encoding="utf-8")
    assert "LangGraph" in md_text and "[^REF_1]" in md_text

    with page.expect_download() as pdf_dl_info:
        page.get_by_role("button", name="Xuất", exact=True).click()
        page.get_by_role("menuitem", name="PDF (.pdf)").click()
    pdf_dl = pdf_dl_info.value
    assert pdf_dl.suggested_filename.endswith(".pdf")
    pdf_path = pdf_dl.path()
    assert pdf_path is not None
    pdf_bytes = Path(pdf_path).read_bytes()
    assert pdf_bytes.startswith(b"%PDF-") and len(pdf_bytes) > 500

    with page.expect_download() as bib_dl_info:
        page.get_by_role("button", name="Xuất", exact=True).click()
        page.get_by_role("menuitem", name="BibTeX (.bib)").click()
    bib_dl = bib_dl_info.value
    assert bib_dl.suggested_filename.endswith(".bib")
    bib_path = bib_dl.path()
    assert bib_path is not None
    bib_text = Path(bib_path).read_text(encoding="utf-8")
    assert "@article{" in bib_text or "@misc{" in bib_text

    # ── Screen 4: KnowledgeGraph ──
    page.get_by_role("link", name=re.compile("Đồ thị tri thức")).click()
    page.wait_for_url(f"**/graph/{session_id}")

    expect(page.locator(".graph-canvas canvas")).to_be_visible()
    expect(page.locator(".graph-error")).to_have_count(0)

    # Filter & search controls work cleanly without crashing canvas
    page.get_by_role("button", name="Source", exact=True).click()
    expect(page.locator(".graph-canvas canvas")).to_be_visible()
    page.get_by_role("button", name="Tất cả", exact=True).click()
    page.get_by_placeholder("Tìm kiếm nút (khái niệm, tác giả, bài báo)...").fill("LangGraph")
    expect(page.locator(".graph-canvas canvas")).to_be_visible()


def test_e2e_cancel_flows_at_hitl1_and_hitl2(page: Page, e2e_servers: E2EServers) -> None:
    """Cancel flow: user cancels at HITL 1 and at HITL 2, verifying CANCELLED on UI & API."""
    from playwright.sync_api import expect

    # ── Flow A: Cancel inside HITL 1 modal ──
    sid1 = _start_session_from_home(
        page,
        e2e_servers.frontend_url,
        "Kiểm thử luồng hủy phiên ngay tại chốt HITL 1",
    )
    hitl1 = page.get_by_role("dialog", name="Phê duyệt kế hoạch nghiên cứu")
    expect(hitl1).to_be_visible()
    hitl1.get_by_role("button", name="Hủy phiên", exact=True).click()
    expect(hitl1).to_be_hidden()

    expect(page.locator(".status-pill")).to_have_attribute("data-status", "CANCELLED")
    expect(page.locator(".status-pill")).to_have_text("Đã hủy")
    expect(page.locator(".error-message")).to_contain_text("Phiên đã bị hủy bởi người dùng.")
    expect(page.locator(".header-actions button", has_text="Hủy phiên")).to_have_count(0)

    status_resp = httpx.get(f"{e2e_servers.backend_url}/api/v1/research/{sid1}", timeout=5.0)
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "CANCELLED"

    # ── Flow B: Approve HITL 1, then cancel inside HITL 2 modal ──
    sid2 = _start_session_from_home(
        page,
        e2e_servers.frontend_url,
        "Kiểm thử luồng hủy phiên tại chốt tuyển chọn nguồn HITL 2",
    )
    hitl1_b = page.get_by_role("dialog", name="Phê duyệt kế hoạch nghiên cứu")
    expect(hitl1_b).to_be_visible()
    hitl1_b.get_by_role("button", name=re.compile("Phê duyệt nguyên bản")).click()

    hitl2_b = page.get_by_role("dialog", name="Tuyển chọn nguồn tài liệu")
    expect(hitl2_b).to_be_visible()
    hitl2_b.get_by_role("button", name="Hủy phiên").click()
    expect(hitl2_b).to_be_hidden()

    expect(page.locator(".status-pill")).to_have_attribute("data-status", "CANCELLED")
    expect(page.locator(".status-pill")).to_have_text("Đã hủy")
    expect(page.locator(".error-message")).to_contain_text("Phiên đã bị hủy bởi người dùng.")

    status_resp2 = httpx.get(f"{e2e_servers.backend_url}/api/v1/research/{sid2}", timeout=5.0)
    assert status_resp2.status_code == 200
    assert status_resp2.json()["status"] == "CANCELLED"


def test_e2e_rewrite_flow_and_max_limit(page: Page, e2e_servers: E2EServers) -> None:
    """Rewrite flow (HITL 3): validation -> 2 rewrites -> max limit disables rewrite -> publish."""
    from playwright.sync_api import expect

    session_id = _start_session_from_home(
        page,
        e2e_servers.frontend_url,
        "Kiểm thử vòng viết lại HITL 3 và giới hạn tối đa 2 lần",
    )

    # Pass HITL 1 & HITL 2
    hitl1 = page.get_by_role("dialog", name="Phê duyệt kế hoạch nghiên cứu")
    expect(hitl1).to_be_visible()
    hitl1.get_by_role("button", name=re.compile("Phê duyệt nguyên bản")).click()

    hitl2 = page.get_by_role("dialog", name="Tuyển chọn nguồn tài liệu")
    expect(hitl2).to_be_visible()
    hitl2.get_by_role("button", name=re.compile("Xác nhận đọc sâu")).click()

    # ── HITL 3: Initial draft (0/2) ──
    hitl3 = page.get_by_role("dialog", name="Duyệt báo cáo nháp")
    expect(hitl3).to_be_visible()
    expect(hitl3).to_contain_text("Lượt viết lại: 0 / 2")

    # Empty feedback validation
    hitl3.get_by_role("button", name="Yêu cầu viết lại").click()
    hitl3.get_by_role("button", name="Gửi yêu cầu viết lại").click()
    expect(hitl3.locator(".error-message")).to_contain_text("Vui lòng nhập phản hồi")

    # ── Rewrite #1 ──
    feedback_1 = "Bổ sung so sánh độ trễ và cơ chế phục hồi checkpoint"
    hitl3.locator(".rewrite-box").get_by_text("3. Phân tích Chuyên sâu & Ma trận So sánh").click()
    hitl3.locator("textarea").fill(feedback_1)
    hitl3.get_by_role("button", name="Gửi yêu cầu viết lại").click()

    # Wait for modal to reappear with rewrite_count = 1/2 and updated draft
    expect(hitl3).to_contain_text("Lượt viết lại: 1 / 2")
    expect(hitl3.locator(".draft-preview-box")).to_contain_text("Bản hiệu chỉnh #1")
    expect(hitl3.locator(".draft-preview-box")).to_contain_text(feedback_1)

    # ── Rewrite #2 ──
    feedback_2 = "Nhấn mạnh giới hạn chi phí token 150k và Citation Guard"
    hitl3.get_by_role("button", name="Yêu cầu viết lại").click()
    hitl3.locator("textarea").fill(feedback_2)
    hitl3.get_by_role("button", name="Gửi yêu cầu viết lại").click()

    # Wait for modal with rewrite_count = 2/2 and disabled rewrite button
    expect(hitl3).to_contain_text("Lượt viết lại: 2 / 2")
    expect(hitl3.locator(".draft-preview-box")).to_contain_text("Bản hiệu chỉnh #2")
    expect(hitl3.locator(".draft-preview-box")).to_contain_text(feedback_2)
    expect(hitl3.get_by_role("button", name="Yêu cầu viết lại")).to_be_disabled()

    # Approve final revised report
    hitl3.get_by_role("button", name=re.compile("Phê duyệt & Xuất bản")).click()
    expect(hitl3).to_be_hidden()
    expect(page.locator(".status-pill")).to_have_attribute("data-status", "COMPLETED")
    expect(page.locator(".status-pill")).to_have_text("Hoàn tất")

    # Verify revised report persisted and displayed on Screen 3
    page.get_by_role("button", name=re.compile("Mở báo cáo chi tiết")).click()
    page.wait_for_url(f"**/report/{session_id}")
    expect(page.locator("article.markdown-body")).to_contain_text("Bản hiệu chỉnh #2")
    expect(page.locator("article.markdown-body")).to_contain_text(feedback_2)


def test_e2e_reload_recovers_pending_hitl_state(page: Page, e2e_servers: E2EServers) -> None:
    """Reloading the browser mid-session restores the pending HITL modal and status."""
    from playwright.sync_api import expect

    _start_session_from_home(
        page,
        e2e_servers.frontend_url,
        "Kiểm thử khôi phục trạng thái HITL sau khi tải lại trang",
    )
    hitl1 = page.get_by_role("dialog", name="Phê duyệt kế hoạch nghiên cứu")
    expect(hitl1).to_be_visible()

    page.reload(wait_until="domcontentloaded")
    expect(page.locator(".status-pill")).to_have_attribute("data-status", "WAITING_PLAN_APPROVAL")
    expect(page.locator(".status-pill")).to_have_text("Chờ duyệt kế hoạch")
    expect(page.get_by_role("dialog", name="Phê duyệt kế hoạch nghiên cứu")).to_be_visible()


def test_e2e_v1_1_hitl1_replan_hitl3_audit_diff_and_bilingual(
    page: Page,
    e2e_servers: E2EServers,
) -> None:
    """v1.1 E2E: Research Goal + Language selectors -> HITL 1 rationale & 1-shot replan -> HITL 3 Audit Bar, Diff & ENG translation."""
    from playwright.sync_api import expect

    page.goto(e2e_servers.frontend_url, wait_until="domcontentloaded")

    # Screen 1 v1.1 controls: char counter, Research Goal cards, Output Language selector
    topic = "Khảo sát kiến trúc LangGraph, CrewAI và AutoGen cho ứng dụng sản xuất"
    page.locator("#research-question").fill(topic)
    expect(page.locator(".char-counter")).to_contain_text(f"{len(topic)} / 2000")
    page.get_by_role("button", name=re.compile("Nhập môn & Tổng quan")).click()
    page.get_by_role("button", name=re.compile("Tiếng Việt")).click()
    page.get_by_role("button", name="Bắt đầu nghiên cứu").click()

    page.wait_for_url(re.compile(r".*/research/[0-9a-f-]+$"))
    session_id = page.url.rsplit("/", 1)[-1]

    # HITL 1 v1.1: domain/goal badges, beginner rationale, and 1-shot AI replan
    hitl1 = page.get_by_role("dialog", name="Phê duyệt kế hoạch nghiên cứu")
    expect(hitl1).to_be_visible()
    expect(hitl1).to_contain_text("Multi-Agent AI Systems")
    expect(hitl1).to_contain_text("Nhập môn & Tổng quan")
    expect(hitl1.locator(".plan-rationale")).to_have_count(3)

    replan_toggle = hitl1.locator(".replan-toggle-btn")
    replan_toggle.click()
    hitl1.locator(".replan-textarea").fill("Tập trung hơn vào triển khai thực tế tại doanh nghiệp")
    hitl1.get_by_role("button", name=re.compile("Đề xuất lại kế hoạch")).click()

    # Reappears with 1/1 replan exhausted
    expect(hitl1).to_be_visible()
    expect(hitl1.locator(".replan-toggle-btn")).to_be_disabled()
    expect(hitl1.locator(".replan-toggle-btn")).to_contain_text("Đã dùng 1/1")

    hitl1.get_by_role("button", name=re.compile("Phê duyệt nguyên bản")).click()

    # HITL 2: Approve all sources
    hitl2 = page.get_by_role("dialog", name="Tuyển chọn nguồn tài liệu")
    expect(hitl2).to_be_visible()
    hitl2.get_by_role("button", name=re.compile("Xác nhận đọc sâu")).click()

    # HITL 3 v1.1: Audit Summary Bar, Version Switcher, Diff view, and Bilingual ENG switch
    hitl3 = page.get_by_role("dialog", name="Duyệt báo cáo nháp")
    expect(hitl3).to_be_visible()
    expect(hitl3.locator(".audit-summary-bar")).to_contain_text("Độ phủ:")
    expect(hitl3.locator(".audit-summary-bar")).to_contain_text("Trích dẫn hợp lệ:")
    expect(hitl3.get_by_role("button", name="Bản gốc v0")).to_be_visible()

    # Surgical rewrite on Section 3 -> creates v1
    hitl3.get_by_role("button", name="Yêu cầu viết lại").click()
    hitl3.locator(".rewrite-box").get_by_text("3. Phân tích Chuyên sâu & Ma trận So sánh").click()
    hitl3.locator("textarea").fill("Nhấn mạnh kiểm soát luồng tất định ở Mục 3")
    hitl3.get_by_role("button", name="Gửi yêu cầu viết lại").click()

    expect(hitl3).to_contain_text("Lượt viết lại: 1 / 2")
    expect(hitl3.get_by_role("button", name="Bản sửa v1")).to_be_visible()

    # Toggle Diff view
    hitl3.get_by_role("button", name=re.compile("Xem thay đổi so với bản trước")).click()
    expect(hitl3.locator(".diff-view")).to_be_visible()
    hitl3.get_by_role("button", name=re.compile("Xem thay đổi so với bản trước")).click()

    # Switch to English in HITL 3 modal (Option B protected-token translation)
    hitl3.locator(".bilingual-switcher").get_by_role("button", name=re.compile("English")).click()
    expect(hitl3.locator(".draft-preview-box")).to_contain_text("Multi-Agent Architecture Survey")
    expect(hitl3.locator(".draft-preview-box")).to_contain_text("Executive Summary")

    # Approve the translated English version -> publishes English report on Screen 3
    hitl3.get_by_role("button", name=re.compile("Phê duyệt & Xuất bản")).click()
    expect(hitl3).to_be_hidden()
    expect(page.locator(".status-pill")).to_have_attribute("data-status", "COMPLETED")
    expect(page.locator(".status-pill")).to_have_text("Hoàn tất")

    page.get_by_role("button", name=re.compile("Mở báo cáo chi tiết")).click()
    page.wait_for_url(f"**/report/{session_id}")
    expect(page.locator("article.markdown-body")).to_contain_text("Multi-Agent Architecture Survey")
    expect(page.locator(".bilingual-switcher")).to_be_visible()
