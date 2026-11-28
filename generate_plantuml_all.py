# -*- coding: utf-8 -*-
"""
Script to generate all 46 PlantUML source files (.puml) for Mowsis Deep Research Agent
Matching the specifications in phan_tich_he_thong.tex.
"""

import os

SKINPARAM_COMMON = """
skinparam shadowing false
skinparam defaultFontName Arial
skinparam defaultFontSize 12
skinparam roundCorner 6
skinparam dpi 300
skinparam ArrowColor #2C3E50
skinparam ActorBorderColor #2C3E50
skinparam ActorBackgroundColor #EBF5FB
"""

SKINPARAM_SEQ = SKINPARAM_COMMON + """
skinparam sequenceLifeLineBorderColor #2C3E50
skinparam sequenceLifeLineBackgroundColor #EAECEE
skinparam participantBorderColor #2C3E50
skinparam participantBackgroundColor #EBF5FB
skinparam boundaryBorderColor #2980B9
skinparam boundaryBackgroundColor #E8F8F5
skinparam controlBorderColor #27AE60
skinparam controlBackgroundColor #EAFAF1
skinparam entityBorderColor #8E44AD
skinparam entityBackgroundColor #F4ECF7
skinparam databaseBorderColor #D35400
skinparam databaseBackgroundColor #FBEEE6
skinparam noteBackgroundColor #FEF9E7
skinparam noteBorderColor #F39C12
"""

SKINPARAM_ACT = SKINPARAM_COMMON + """
skinparam activityBorderColor #2C3E50
skinparam activityBackgroundColor #EBF5FB
skinparam activityDiamondBorderColor #2980B9
skinparam activityDiamondBackgroundColor #FEF9E7
skinparam swimlaneBorderColor #BDC3C7
skinparam swimlaneTitleFontStyle bold
"""

SKINPARAM_CLASS = SKINPARAM_COMMON + """
skinparam classBorderColor #2C3E50
skinparam classBackgroundColor #FDFEFE
skinparam classHeaderBackgroundColor #EBF5FB
skinparam packageBorderColor #7F8C8D
skinparam packageBackgroundColor #FAFAFA
"""

SKINPARAM_STATE = SKINPARAM_COMMON + """
skinparam stateBorderColor #2C3E50
skinparam stateBackgroundColor #EBF5FB
skinparam stateStartColor #27AE60
skinparam stateEndColor #C0392B
"""

DIAGRAMS = {}

# ==========================================
# 1. OVERVIEW DIAGRAMS (5 files)
# ==========================================

DIAGRAMS["00a_overview_core.puml"] = f"""@startuml
{SKINPARAM_COMMON}
left to right direction
title Sơ đồ Ca sử dụng Tổng quát: Nhóm Core MVP (UC-01 đến UC-08)

actor "Nghiên cứu viên\\n(Researcher)" as User
actor "LangGraph Core Agent" as Agent <<System>>
actor "Google Gemini API" as Gemini <<Service>>
actor "Semantic Scholar API" as Scholar <<Service>>
actor "Tavily Search API" as Tavily <<Service>>

rectangle "Hệ thống Mowsis (Core MVP Scope)" {{
  usecase "UC-01: Khởi tạo chủ đề & cấu hình" as UC01
  usecase "UC-02: Phân tích yêu cầu & lập kế hoạch" as UC02
  usecase "UC-03: Phê duyệt kế hoạch (HITL 1)" as UC03
  usecase "UC-04: Giám sát tiến trình thời gian thực" as UC04
  usecase "UC-05: Thu thập & đọc sâu tài liệu" as UC05
  usecase "UC-06: Bóc tách tri thức & phản tư" as UC06
  usecase "UC-07: Tổng hợp báo cáo & kiểm định" as UC07
  usecase "UC-08: Xem & xuất bản báo cáo (.md)" as UC08
}}

User --> UC01
User --> UC03
User --> UC04
User --> UC08

UC01 .> UC02 : <<include>>
UC02 .> UC03 : <<include>>
UC03 .> UC04 : <<include>>
UC04 .> UC05 : <<include>>
UC05 .> UC06 : <<include>>
UC06 .> UC07 : <<include>>
UC07 .> UC08 : <<include>>

UC02 <-- Agent
UC05 <-- Agent
UC06 <-- Agent
UC07 <-- Agent

UC02 --> Gemini
UC05 --> Scholar
UC05 --> Tavily
UC06 --> Gemini
UC07 --> Gemini
@enduml
"""

DIAGRAMS["00b_overview_ext.puml"] = f"""@startuml
{SKINPARAM_COMMON}
left to right direction
title Sơ đồ Ca sử dụng Tổng quát: Nhóm Extended Scope (UC-09 đến UC-13)

actor "Nghiên cứu viên\\n(Researcher)" as User
actor "Google OAuth2" as OAuth <<Service>>
actor "Neo4j Graph Engine" as Neo4j <<Service>>

rectangle "Hệ thống Mowsis (Extended Scope)" {{
  usecase "UC-08: Xem báo cáo khoa học" as UC08 <<Core>>
  usecase "UC-01: Khởi tạo phiên" as UC01 <<Core>>
  usecase "UC-05: Thu thập tài liệu" as UC05 <<Core>>
  
  usecase "UC-09: Khám phá đồ thị tri thức" as UC09
  usecase "UC-10: Đăng nhập & quản lý sở thích" as UC10
  usecase "UC-11: Xuất báo cáo PDF & BibTeX" as UC11
  usecase "UC-12: Tuyển chọn nguồn (HITL 2)" as UC12
  usecase "UC-13: Phản hồi & học sở thích" as UC13
}}

User --> UC09
User --> UC10
User --> UC11
User --> UC12
User --> UC13

UC09 .> UC08 : <<extend>>
UC11 .> UC08 : <<extend>>
UC10 .> UC01 : <<extend>>
UC12 .> UC05 : <<extend>>
UC13 .> UC12 : <<extend>>
UC13 .> UC10 : <<include>>

UC09 --> Neo4j
UC10 --> OAuth
@enduml
"""

DIAGRAMS["01_domain.puml"] = f"""@startuml
{SKINPARAM_CLASS}
title Mô hình Miền (Domain Model) - Hệ thống Mowsis

package "Quản lý Người dùng & Sở thích" {{
  class User {{
    +user_id: UUID
    +email: String
    +full_name: String
    +avatar_url: String
    +created_at: DateTime
  }}

  class UserPreference {{
    +preference_id: UUID
    +negative_domains: List<String>
    +disliked_patterns: List<String>
    +preferred_types: List<String>
    +min_citation_count: Integer
    +updated_at: DateTime
  }}
}}

package "Quản lý Phiên & Kế hoạch" {{
  class ResearchSession {{
    +session_id: UUID
    +user_query: String
    +depth_level: DepthEnum
    +status: SessionStatusEnum
    +loop_count: Integer
    +tokens_used: Integer
    +created_at: DateTime
  }}

  class ResearchPlan {{
    +plan_id: UUID
    +topic: String
    +created_at: DateTime
  }}

  class SubQuestion {{
    +question_id: UUID
    +aspect: AspectEnum
    +query_string: String
    +target_source: SourceTypeEnum
  }}
}}

package "Tri thức Thu thập & Đồ thị" {{
  class Source {{
    +source_id: String
    +title: String
    +url: String
    +year: Integer
    +doi: String
    +tier: TierEnum
    +is_curated: Boolean
  }}

  class Chunk {{
    +chunk_id: Integer
    +text: String
    +vector_id: UUID
    +page_number: Integer
  }}

  class Finding {{
    +finding_id: UUID
    +claim: String
    +evidence: String
    +confidence: Float
  }}

  class Author {{
    +author_id: String
    +name: String
  }}

  class Concept {{
    +concept_id: String
    +name: String
    +description: String
  }}
}}

package "Báo cáo & Trích dẫn" {{
  class Report {{
    +report_id: UUID
    +markdown_content: String
    +generated_at: DateTime
  }}

  class Citation {{
    +citation_id: UUID
    +ref_tag: String
    +http_status: Integer
    +is_valid: Boolean
  }}
}}

User "1" *-- "0..1" UserPreference : sở hữu >
User "1" *-- "0..*" ResearchSession : thực hiện >
ResearchSession "1" *-- "1" ResearchPlan : có >
ResearchPlan "1" *-- "3..5" SubQuestion : gồm >
ResearchSession "1" *-- "0..*" Source : thu thập >
Source "1" *-- "0..*" Chunk : phân đoạn >
Chunk "1" *-- "0..*" Finding : bóc tách >
ResearchSession "1" *-- "0..1" Report : sinh ra >
Report "1" *-- "0..*" Citation : chứa >
Citation "*" --> "1" Source : trỏ tới >

Author "*" -- "*" Source : AUTHORED >
Source "*" -- "*" Source : CITES >
Source "*" -- "*" Concept : DISCUSSES >
Finding "*" -- "1" Source : EXTRACTED_FROM >
Finding "*" -- "*" Concept : SUPPORTS / CONTRADICTS >
@enduml
"""

DIAGRAMS["02_state.puml"] = f"""@startuml
{SKINPARAM_STATE}
title Sơ đồ Chuyển Trạng thái của ResearchSession

[*] --> INITIALIZED : UC-01 Khởi tạo phiên
INITIALIZED --> PLANNING : Kích hoạt Planner Node
PLANNING --> WAITING_PLAN_APPROVAL : Sinh kế hoạch thành công (HITL 1)

state WAITING_PLAN_APPROVAL {{
  [*] --> XemKeHoach
  XemKeHoach --> ChinhSua : Người dùng sửa/thêm truy vấn
  ChinhSua --> XemKeHoach : Cập nhật danh sách
}}

WAITING_PLAN_APPROVAL --> CANCELLED : Người dùng chọn Hủy
WAITING_PLAN_APPROVAL --> SEARCHING : UC-03 Người dùng duyệt kế hoạch

SEARCHING --> WAITING_SOURCE_CURATION : Thu thập nguồn xong (HITL 2 tùy chọn)
WAITING_SOURCE_CURATION --> READING_AND_INGESTING : Duyệt danh sách nguồn
SEARCHING --> READING_AND_INGESTING : Chế độ tự động

READING_AND_INGESTING --> EXTRACTING_FINDINGS : Bóc tách PDF & Cào web xong
EXTRACTING_FINDINGS --> BUILDING_KG : Trích xuất Findings xong
BUILDING_KG --> REFLECTING : Cập nhật Neo4j xong (hoặc bỏ qua)

state REFLECTING <<choice>>
REFLECTING --> SEARCHING : Coverage < 0.75 VÀ Loop < MaxLoops (Lặp phản tư)
REFLECTING --> SYNTHESIZING : Coverage >= 0.75 HOẶC Loop >= MaxLoops

SYNTHESIZING --> WAITING_REPORT_APPROVAL : Sinh báo cáo xong (HITL 3 tùy chọn)
WAITING_REPORT_APPROVAL --> SYNTHESIZING : Người dùng yêu cầu viết lại
WAITING_REPORT_APPROVAL --> COMPLETED : Người dùng phê duyệt báo cáo
SYNTHESIZING --> COMPLETED : Hoàn tất kiểm định Citation Guardrail

COMPLETED --> [*]
CANCELLED --> [*]

INITIALIZED --> FAILED : Lỗi hệ thống nghiêm trọng
PLANNING --> FAILED : Quá giới hạn retry LLM
SEARCHING --> FAILED : Lỗi kết nối mạng/API
FAILED --> [*]
@enduml
"""

DIAGRAMS["03_activity_overall.puml"] = f"""@startuml
{SKINPARAM_ACT}
title Sơ đồ Hoạt động Tổng thể: Chu trình Nghiên cứu Tự chủ

|Nghiên cứu viên (User)|
start
:Nhập đề tài nghiên cứu;
:Chọn cấu hình (Năm, Độ sâu, PDF);
:Nhấn nút Start Research;

|LangGraph Core Engine|
:Tạo phiên ResearchSession (INITIALIZED);
:Planner Node phân tích yêu cầu;
:Bóc tách Abstract từ PDF đính kèm (nếu có);
:Sinh 3-5 câu hỏi phụ đa khía cạnh;
:Lưu Checkpoint & phát sự kiện WAITING_APPROVAL;

|Nghiên cứu viên (User)|
:Xem xét danh sách câu hỏi phụ;
if (Chấp thuận kế hoạch?) then (Có / Đã chỉnh sửa)
  :Nhấn nút Phê duyệt kế hoạch;
else (Không)
  :Nhấn nút Hủy phiên;
  |LangGraph Core Engine|
  :Đánh dấu CANCELLED;
  stop
endif

|LangGraph Core Engine|
:Resume State từ Checkpoint;
repeat
  :Searcher Node gửi truy vấn;
  
  |Dịch vụ bên ngoài (APIs & Storage)|
  fork
    :Semantic Scholar API: Tìm papers;
  fork again
    :Tavily API: Tìm web kỹ thuật;
  end fork
  :Lọc trùng lặp & chuẩn hóa siêu dữ liệu;

  |LangGraph Core Engine|
  :Reader Node tải PDF & cào web;
  :PyMuPDF4LLM chuyển đổi PDF sang Markdown;
  :Extractor Node bóc tách Claim, Evidence, Baselines;
  
  |Dịch vụ bên ngoài (APIs & Storage)|
  :Gọi Gemini Embedding (text-embedding-005);
  :Lưu Vectors vào Qdrant;
  if (Bật Neo4j?) then (Có)
    :Lưu Concept & Author vào Neo4j;
  endif

  |LangGraph Core Engine|
  :Reflector Node tính Coverage Score;
  :Kiểm tra lỗ hổng tri thức;
backward:Sinh truy vấn bổ sung;
repeat while (Coverage < 0.75 VÀ Loop < 3?) is (Đúng) not (Sai)

:Synthesizer Node tổng hợp báo cáo 5 phần;
:Citation Guardrail xác thực 100% link sống;
:Lưu báo cáo vào PostgreSQL;

|Nghiên cứu viên (User)|
:Xem toàn văn báo cáo Markdown;
:Khám phá trích dẫn & tải tệp xuất bản;
stop
@enduml
"""

print(f"Defined {len(DIAGRAMS)} overview diagrams.")

# ==========================================
# 2. USE CASE SPECIFIC DIAGRAMS (UC-01 to UC-13)
# ==========================================

UC_DATA = [
    ("uc01", "Khởi tạo chủ đề và cấu hình nghiên cứu", "ResearchInput.tsx", "ResearchController", "ResearchSession", "PyMuPDF4LLM", "F01"),
    ("uc02", "Phân tích yêu cầu đề tài và sinh kế hoạch", "ResearchProgress.tsx", "PlannerNode", "ResearchPlan", "Gemini API", "F02"),
    ("uc03", "Phê duyệt và hiệu chỉnh kế hoạch (HITL 1)", "PlanApprovalModal", "ResumeController", "ResearchPlan", "Checkpointer", "F02"),
    ("uc04", "Giám sát tiến trình thời gian thực", "ResearchProgress.tsx", "WebSocketManager", "ResearchSession", "EventBuffer", "NFR-02"),
    ("uc05", "Thu thập và đọc sâu tài liệu đa nguồn", "SourceListUI", "SearcherNode", "Source", "Semantic Scholar & Tavily", "F03"),
    ("uc06", "Bóc tách tri thức và tự đánh giá phản tư", "FindingViewer", "ReflectorNode", "Finding", "Qdrant & Gemini", "F04, F05"),
    ("uc07", "Tổng hợp báo cáo và kiểm định trích dẫn", "ReportEngine", "SynthesizerNode", "Report", "CitationGuard", "F06"),
    ("uc08", "Xem, tương tác trích dẫn và xuất bản báo cáo", "ReportView.tsx", "ReportController", "Report", "ExportService", "F06"),
    ("uc09", "Tương tác và khám phá đồ thị tri thức Neo4j", "KnowledgeGraph.tsx", "GraphController", "Concept", "Neo4j DB", "FE-01"),
    ("uc10", "Đăng nhập Google và quản lý hồ sơ sở thích", "SettingsModal", "AuthController", "UserPreference", "Google OAuth2", "FE-04"),
    ("uc11", "Xuất báo cáo PDF và BibTeX", "ExportMenu", "ExportController", "Citation", "BibTeXBuilder", "FE-03"),
    ("uc12", "Tuyển chọn nguồn tài liệu (HITL 2)", "SourceCurationModal", "CurationController", "Source", "Checkpointer", "FE-02"),
    ("uc13", "Phản hồi nguồn và học sở thích cá nhân", "FeedbackButton", "PreferenceLearner", "UserPreference", "Gemini API", "FE-04"),
]

for code, name, boundary, control, entity, ext, req in UC_DATA:
    # 1. Local Use Case Diagram
    DIAGRAMS[f"{code}_ucd.puml"] = f"""@startuml
{SKINPARAM_COMMON}
left to right direction
title {code.upper()}: Sơ đồ Ca sử dụng Cục bộ - {name}

actor "Nghiên cứu viên\\n(Researcher)" as User
actor "{ext}" as ExtService <<Service>>

rectangle "Phân hệ Xử lý {code.upper()}" {{
  usecase "{code.upper()}: {name}" as CurrentUC
}}

User --> CurrentUC
CurrentUC --> ExtService
@enduml
"""

    # 2. Activity Diagram
    DIAGRAMS[f"{code}_act.puml"] = f"""@startuml
{SKINPARAM_ACT}
title {code.upper()}: Sơ đồ Hoạt động - {name}

|Người dùng (User)|
start
:Kích hoạt hành động cho {code.upper()};

|{boundary} (Boundary)|
:Hiển thị giao diện tương ứng;
:Thu nhận thông tin và validate;
:Gửi yêu cầu xử lý;

|{control} (Control)|
:Tiếp nhận yêu cầu;
:Kiểm tra nghiệp vụ & trạng thái;

|{ext} (External / Service)|
:Thực thi tác vụ ({ext});
:Trả kết quả xử lý;

|{entity} (Entity/Storage)|
:Cập nhật dữ liệu vào {entity};

|{boundary} (Boundary)|
:Nhận phản hồi thành công;
:Hiển thị thông báo hoặc cập nhật giao diện;

|Người dùng (User)|
:Nhận kết quả và tiếp tục quy trình;
stop
@enduml
"""

# Specific Sequence Diagrams for each UC
DIAGRAMS["uc01_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-01: Khởi tạo Chủ đề & Cấu hình Nghiên cứu

actor "Người dùng" as User
boundary "ResearchInput.tsx" as UI
control "ResearchController" as Ctrl
control "PDFIngestService" as PDFService
entity "ResearchSession" as Session
database "PostgreSQL" as PG
database "Qdrant" as Qdrant

User -> UI: 1. Nhập đề tài, chọn năm, độ sâu, đính kèm PDF
User -> UI: 2. Nhấn nút "Start"
activate UI
UI -> Ctrl: 3. POST /research/start (topic, depth, years, pdf)
activate Ctrl

Ctrl -> Ctrl: 4. Validate dữ liệu (Topic không rỗng, PDF <= 25MB)
Ctrl -> Session: 5. create(status = INITIALIZED)
activate Session
Session -> PG: 6. INSERT INTO research_sessions
deactivate Session

opt Người dùng có đính kèm file PDF
  Ctrl -> PDFService: 7. ingest_pdf(file)
  activate PDFService
  PDFService -> PDFService: 8. Parse text & extract Abstract
  PDFService -> Qdrant: 9. Index PDF chunks & embeddings
  PDFService --> Ctrl: 10. PDF metadata (title, abstract)
  deactivate PDFService
end

Ctrl --> UI: 11. Trả về session_id
deactivate Ctrl
UI -> UI: 12. Mở kết nối WebSocket (UC-04)
UI --> User: 13. Chuyển sang màn hình Live Progress
deactivate UI
@enduml
"""

DIAGRAMS["uc02_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-02: Phân tích Yêu cầu Đề tài & Sinh Kế hoạch

control "PlannerNode" as Planner
control "LangGraph Engine" as LG
participant "Gemini API\\n(Flash 2.5)" as LLM
entity "ResearchPlan" as Plan
entity "SubQuestion" as SubQ
database "PostgreSQL" as PG
boundary "ResearchProgress.tsx" as UI

LG -> Planner: 1. invoke(state: topic, depth, pdf_context)
activate Planner
Planner -> LLM: 2. Gửi prompt phân rã đề tài đa khía cạnh (Lý thuyết, SOTA, Benchmark, Gap)
activate LLM
LLM --> Planner: 3. Trả về JSON 3-5 câu hỏi phụ kèm phân loại nguồn
deactivate LLM

Planner -> Plan: 4. Khởi tạo ResearchPlan
activate Plan
Plan -> SubQ: 5. Tạo 3-5 đối tượng SubQuestion
Plan -> PG: 6. Lưu Kế hoạch & SubQuestions
deactivate Plan

Planner -> LG: 7. Cập nhật State & kích hoạt interrupt(HITL 1)
LG -> PG: 8. Lưu Checkpoint snapshot
LG -> UI: 9. WebSocket event: "WAITING_USER_APPROVAL"
deactivate Planner
UI --> UI: 10. Hiển thị Modal duyệt kế hoạch
@enduml
"""

DIAGRAMS["uc03_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-03: Phê duyệt & Hiệu chỉnh Kế hoạch (HITL 1)

actor "Người dùng" as User
boundary "PlanApprovalModal" as Modal
control "ResumeController" as Ctrl
control "Checkpointer" as CP
control "LangGraph Engine" as LG
entity "ResearchPlan" as Plan
database "PostgreSQL" as PG

User -> Modal: 1. Xem danh sách câu hỏi phụ
opt Người dùng chỉnh sửa
  User -> Modal: 2. Sửa/thêm/xóa câu hỏi phụ
end
User -> Modal: 3. Nhấn "Phê duyệt & Tiếp tục"
activate Modal

Modal -> Ctrl: 4. POST /research/{'{id}'}/resume (approved_plan)
activate Ctrl
Ctrl -> Plan: 5. update_plan(approved_questions)
Plan -> PG: 6. UPDATE research_plans
Ctrl -> CP: 7. load_checkpoint(session_id)
activate CP
CP --> Ctrl: 8. State snapshot
deactivate CP

Ctrl -> LG: 9. resume_graph(State + approved_plan)
deactivate Ctrl
activate LG
LG -> PG: 10. Cập nhật status = RUNNING
LG -> Modal: 11. WebSocket event: "SEARCHING"
deactivate LG
Modal --> User: 12. Đóng Modal & kích hoạt thanh tiến trình
deactivate Modal
@enduml
"""

DIAGRAMS["uc04_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-04: Giám sát Tiến trình Thời gian thực qua WebSocket

actor "Người dùng" as User
boundary "ResearchProgress.tsx" as UI
control "WebSocketManager" as WSM
control "EventBuffer" as Buffer
control "LangGraph Engine" as LG

User -> UI: 1. Mở màn hình tiến trình
UI -> WSM: 2. ws://.../ws/research/{'{session_id}'}
activate WSM
WSM --> UI: 3. Connection Established (Handshake OK)

loop Trong suốt quá trình Agent vận hành
  LG -> WSM: 4. emit(event: NODE_STARTED | PAPERS_FOUND | THOUGHT_DELTA)
  WSM -> Buffer: 5. Thêm vào buffer sự kiện
  WSM -> UI: 6. Stream JSON payload qua WebSocket
  UI -> UI: 7. Cập nhật thanh tiến trình, hiển thị log nhận thức
end

opt Mất kết nối mạng
  UI -> UI: 8. Phát hiện rớt kết nối
  UI -> WSM: 9. Tự động kết nối lại (Auto-reconnect)
  WSM -> Buffer: 10. Lấy lại các sự kiện chưa nhận
  WSM --> UI: 11. Đồng bộ lại toàn bộ trạng thái tiến trình
end
deactivate WSM
@enduml
"""

DIAGRAMS["uc05_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-05: Thu thập & Đọc sâu Tài liệu Học thuật Đa nguồn

control "SearcherNode" as Searcher
control "RateLimiter" as Limiter
participant "Semantic Scholar API" as Scholar
participant "Tavily Search API" as Tavily
control "ReaderNode" as Reader
control "PyMuPDF4LLM" as PDFParser
entity "Source" as SourceEntity
database "PostgreSQL" as PG

Searcher -> Limiter: 1. Kiểm tra hạn ngạch rate limit (aiolimiter)
activate Searcher
Limiter --> Searcher: 2. Được phép gửi request

par Tìm kiếm học thuật & web
  Searcher -> Scholar: 3. GET /paper/search (Sub-queries)
  activate Scholar
  Scholar --> Searcher: 4. Danh sách papers (DOI, citations, PDF links)
  deactivate Scholar
else
  Searcher -> Tavily: 5. POST /search (Web queries)
  activate Tavily
  Tavily --> Searcher: 6. Web clean content & URLs
  deactivate Tavily
end

Searcher -> Searcher: 7. Khử trùng lặp (Deduplication theo DOI & URL)
Searcher -> Reader: 8. Chuyển danh sách tài liệu cần đọc sâu
deactivate Searcher
activate Reader

loop Cho từng tài liệu thu thập
  opt Tài liệu là file PDF
    Reader -> PDFParser: 9. parse_pdf(pdf_bytes)
    activate PDFParser
    PDFParser --> Reader: 10. Trả về Markdown cấu trúc (bảng, công thức)
    deactivate PDFParser
  end
  Reader -> SourceEntity: 11. Lưu Source & nội dung toàn văn
  SourceEntity -> PG: 12. INSERT INTO sources
end
deactivate Reader
@enduml
"""

DIAGRAMS["uc06_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-06: Bóc tách Tri thức & Tự Đánh giá Phản tư

control "ExtractorNode" as Extractor
participant "Gemini API\\n(Flash 2.5)" as LLM
control "EmbeddingService" as Embed
database "Qdrant Vector DB" as Qdrant
control "ReflectorNode" as Reflector
control "KGBuilder" as KG
database "Neo4j DB" as Neo4j

Extractor -> LLM: 1. Prompt trích xuất: Problem, Method, Dataset, Baseline, Metric
activate Extractor
LLM --> Extractor: 2. Structured JSON Findings <Claim, Evidence, SourceID>
Extractor -> Embed: 3. Chunk text & embed (text-embedding-005)
activate Embed
Embed --> Extractor: 4. Vectors 768-chiều
deactivate Embed
Extractor -> Qdrant: 5. Upsert points (vector + metadata payload)
deactivate Extractor

opt Cờ ENABLE_NEO4J == True
  KG -> Neo4j: 6. MERGE Concepts, Authors, Citations
end

Reflector -> LLM: 7. Prompt đối chiếu Findings với Research Plan ban đầu
activate Reflector
LLM --> Reflector: 8. Trả về Coverage Score (0.0 - 1.0) & Gaps

alt Coverage < 0.75 VÀ loop_count < 3
  Reflector -> Reflector: 9. Sinh truy vấn bổ sung & loop_count++
  Reflector --> Reflector: 10. Chuyển hướng về SearcherNode (Lặp lại UC-05)
else Coverage >= 0.75 HOẶC loop_count >= 3
  Reflector --> Reflector: 11. Đủ dữ liệu -> Chuyển sang SynthesizerNode (UC-07)
end
deactivate Reflector
@enduml
"""

DIAGRAMS["uc07_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-07: Tổng hợp Báo cáo Chuyên khảo & Kiểm định Trích dẫn

control "SynthesizerNode" as Synthesizer
database "Qdrant" as Qdrant
participant "Gemini API\\n(Flash 2.5)" as LLM
control "CitationGuard" as Guard
entity "Report" as ReportEntity
database "PostgreSQL" as PG

Synthesizer -> Qdrant: 1. Truy vấn ngữ nghĩa top chunks cho từng phần báo cáo
activate Synthesizer
Qdrant --> Synthesizer: 2. Danh sách Chunks & Findings liên quan

Synthesizer -> LLM: 3. Prompt tổng hợp báo cáo chuyên khảo 5 phần
activate LLM
LLM --> Synthesizer: 4. Báo cáo Markdown kèm thẻ inline [^REF_X]
deactivate LLM

Synthesizer -> Guard: 5. verify_citations(markdown_report)
activate Guard
Guard -> Guard: 6. Quét 100% thẻ [^REF_X], kiểm tra HTTP status 200
Guard -> Guard: 7. Đối soát claims với context (No Citation, No Claim)
Guard --> Synthesizer: 8. Verification Report (Passed: 100%)
deactivate Guard

Synthesizer -> ReportEntity: 9. Lưu báo cáo hoàn chỉnh
ReportEntity -> PG: 10. INSERT INTO final_reports & UPDATE session status = COMPLETED
Synthesizer --> Synthesizer: 11. Phát WebSocket event "RESEARCH_COMPLETED"
deactivate Synthesizer
@enduml
"""

DIAGRAMS["uc08_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-08: Xem, Tương tác Trích dẫn & Xuất bản Báo cáo (.md)

actor "Người dùng" as User
boundary "ReportView.tsx" as UI
control "ReportController" as Ctrl
database "PostgreSQL" as PG

User -> UI: 1. Truy cập trang xem báo cáo
activate UI
UI -> Ctrl: 2. GET /research/{'{id}'}/report
activate Ctrl
Ctrl -> PG: 3. SELECT * FROM final_reports WHERE session_id = ?
PG --> Ctrl: 4. Báo cáo Markdown & danh mục trích dẫn
Ctrl --> UI: 5. Trả về Report Data
deactivate Ctrl

UI -> UI: 6. Render Markdown kèm bảng biểu, code blocks
User -> UI: 7. Di chuột lên thẻ trích dẫn [^REF_X]
UI --> User: 8. Hiển thị Popup Preview (Tiêu đề bài báo, Tác giả, Năm, DOI)

User -> UI: 9. Nhấn nút "Tải file Markdown (.md)"
UI -> UI: 10. Tạo file blob & kích hoạt tải xuống trình duyệt
UI --> User: 11. Lưu file report.md thành công về máy
deactivate UI
@enduml
"""

DIAGRAMS["uc09_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-09: Tương tác & Khám phá Đồ thị Tri thức Neo4j

actor "Người dùng" as User
boundary "KnowledgeGraph.tsx" as UI
control "GraphController" as Ctrl
database "Neo4j DB" as Neo4j

User -> UI: 1. Mở tab "Knowledge Graph"
activate UI
UI -> Ctrl: 2. GET /research/{'{id}'}/graph
activate Ctrl

Ctrl -> Neo4j: 3. MATCH (s:Source)-[r]-(c:Concept) RETURN s, r, c
activate Neo4j
Neo4j --> Ctrl: 4. Nodes & Relationships Cypher Result
deactivate Neo4j

Ctrl --> UI: 5. JSON Graph Data (nodes: [], edges: [])
deactivate Ctrl

UI -> UI: 6. Khởi tạo đồ thị Force-directed canvas
UI --> User: 7. Hiển thị mạng lưới thực thể trực quan

User -> UI: 8. Nhấp chuột vào một nút Concept hoặc Author
UI --> User: 9. Hiển thị Side-panel chi tiết thông tin và bài báo liên quan
deactivate UI
@enduml
"""

DIAGRAMS["uc10_ucd.puml"] = f"""@startuml
{SKINPARAM_COMMON}
left to right direction
title UC-10: Sơ đồ Ca sử dụng Cục bộ - Đăng nhập Google & Quản lý Sở thích

actor "Nghiên cứu viên" as User
actor "Google OAuth2" as OAuth <<Service>>

rectangle "Phân hệ Người dùng & Cá nhân hóa" {{
  usecase "UC-10: Đăng nhập Google & Quản lý sở thích" as UC10
  usecase "UC-10a: Đăng nhập Google OAuth2" as UC10a
  usecase "UC-10b: Quản lý hồ sơ sở thích" as UC10b
}}

User --> UC10
UC10 .> UC10a : <<include>>
UC10 .> UC10b : <<include>>
UC10a --> OAuth
@enduml
"""

DIAGRAMS["uc10a_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-10 (Phần 1): Đăng nhập Google OAuth2 qua Gmail

actor "Người dùng" as User
boundary "LoginButton" as UI
control "AuthController" as Auth
participant "Google OAuth2" as Google
entity "User" as UserEntity
database "PostgreSQL" as PG

User -> UI: 1. Nhấn nút "Đăng nhập với Google"
UI -> Auth: 2. GET /auth/google/login
Auth --> UI: 3. Redirect to Google Consent Screen
UI -> Google: 4. Người dùng cấp quyền tài khoản Gmail
Google --> Auth: 5. Callback kèm Authorization Code
activate Auth

Auth -> Google: 6. Đổi Code lấy ID Token & Profile (email, name, avatar)
Google --> Auth: 7. Profile Payload
Auth -> UserEntity: 8. Find or Create User by email
UserEntity -> PG: 9. UPSERT INTO users
Auth -> Auth: 10. Tạo Session JWT Cookie
Auth --> UI: 11. Đăng nhập thành công
deactivate Auth
UI --> User: 12. Hiển thị thông tin Profile và Avatar góc phải
@enduml
"""

DIAGRAMS["uc10b_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-10 (Phần 2): Quản lý Hồ sơ Sở thích Nghiên cứu

actor "Người dùng" as User
boundary "SettingsModal" as UI
control "PreferenceService" as PrefService
entity "UserPreference" as PrefEntity
database "PostgreSQL" as PG

User -> UI: 1. Mở Cài đặt sở thích (Preferences Dashboard)
UI -> PrefService: 2. GET /user/preferences
PrefService -> PG: 3. SELECT * FROM user_preferences WHERE user_id = ?
PG --> PrefService: 4. Dữ liệu sở thích
PrefService --> UI: 5. JSON Preferences
UI --> User: 6. Hiển thị danh sách Negative Domains, Min Citations

User -> UI: 7. Thêm domain cấm (ví dụ: "medium.com") hoặc xóa luật cũ
User -> UI: 8. Nhấn "Lưu thay đổi"
UI -> PrefService: 9. PUT /user/preferences (updated_rules)
activate PrefService
PrefService -> PrefEntity: 10. validate_and_save()
PrefEntity -> PG: 11. UPDATE user_preferences
PrefService --> UI: 12. 200 OK (Đã cập nhật)
deactivate PrefService
UI --> User: 13. Thông báo lưu thành công
@enduml
"""

DIAGRAMS["uc11_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-11: Xuất Báo cáo Định dạng PDF In ấn & BibTeX

actor "Người dùng" as User
boundary "ExportMenu" as UI
control "ExportController" as Ctrl
control "PDFConverter" as PDFConv
control "BibTeXBuilder" as BibBuilder
database "PostgreSQL" as PG

User -> UI: 1. Chọn định dạng xuất (PDF hoặc BibTeX)
activate UI

alt Người dùng chọn xuất PDF in ấn
  UI -> Ctrl: 2. GET /research/{'{id}'}/export/pdf
  activate Ctrl
  Ctrl -> PG: 3. Lấy Markdown báo cáo & Citations
  Ctrl -> PDFConv: 4. convert_to_pdf(markdown, css_template)
  activate PDFConv
  PDFConv --> Ctrl: 5. PDF binary data (mục lục, số trang chuẩn học thuật)
  deactivate PDFConv
  Ctrl --> UI: 6. File download (Content-Disposition: report.pdf)
  deactivate Ctrl
else Người dùng chọn xuất BibTeX (.bib)
  UI -> Ctrl: 7. GET /research/{'{id}'}/export/bibtex
  activate Ctrl
  Ctrl -> PG: 8. Lấy toàn bộ Sources đã trích dẫn
  Ctrl -> BibBuilder: 9. build_bibtex_entries(sources)
  activate BibBuilder
  BibBuilder --> Ctrl: 10. Chuỗi định dạng @article{...}
  deactivate BibBuilder
  Ctrl --> UI: 11. File download (Content-Disposition: references.bib)
  deactivate Ctrl
end

UI --> User: 12. Lưu tệp thành công vào máy tính
deactivate UI
@enduml
"""

DIAGRAMS["uc12_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-12: Tuyển chọn Nguồn Tài liệu Sâu (HITL 2: Source Curation)

actor "Người dùng" as User
boundary "SourceCurationModal" as UI
control "ResumeController" as Ctrl
control "Checkpointer" as CP
control "LangGraph Engine" as LG
database "PostgreSQL" as PG

LG -> LG: 1. SearcherNode thu thập xong danh sách 15-20 nguồn
LG -> PG: 2. Lưu checkpoint trạng thái
LG -> UI: 3. WebSocket event: "WAITING_SOURCE_CURATION"
activate UI
UI --> User: 4. Hiển thị danh sách nguồn kèm phân hạng Tier 1, 2, 3

User -> UI: 5. Bỏ tick các bài không liên quan, chỉ chọn 5 bài uy tín nhất
User -> UI: 6. Nhấn "Xác nhận nguồn đã chọn"
UI -> Ctrl: 7. POST /research/{'{id}'}/resume (curated_source_ids)
activate Ctrl

Ctrl -> PG: 8. UPDATE sources SET is_curated = True
Ctrl -> CP: 9. resume_state_with_curated_sources()
Ctrl -> LG: 10. Giải phóng Agent chạy tiếp sang ReaderNode
deactivate Ctrl

LG -> UI: 11. WebSocket event: "READING_INGESTING"
UI --> User: 12. Đóng Modal và hiển thị tiến trình đọc sâu
deactivate UI
@enduml
"""

DIAGRAMS["uc13_ucd.puml"] = f"""@startuml
{SKINPARAM_COMMON}
left to right direction
title UC-13: Sơ đồ Ca sử dụng Cục bộ - Phản hồi Nguồn & Học Sở thích

actor "Nghiên cứu viên" as User
actor "Gemini API" as LLM <<Service>>

rectangle "Phân hệ Cá nhân hóa Phản hồi" {{
  usecase "UC-13: Phản hồi nguồn & học sở thích" as UC13
  usecase "UC-13a: Ghi nhận phản hồi & học luật" as UC13a
  usecase "UC-13b: Áp dụng soft penalty phiên sau" as UC13b
}}

User --> UC13
UC13 .> UC13a : <<include>>
UC13 .> UC13b : <<include>>
UC13a --> LLM
@enduml
"""

DIAGRAMS["uc13a_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-13 (Phần 1): Ghi nhận Phản hồi "Không thích" & Học Quy tắc

actor "Người dùng" as User
boundary "FeedbackButton" as UI
control "FeedbackController" as Ctrl
participant "Gemini API" as LLM
control "PreferenceLearner" as Learner
database "PostgreSQL" as PG

User -> UI: 1. Nhấn nút "Không thích nguồn này" kèm lý do (ví dụ: "Blog sơ sài, thiếu code")
UI -> Ctrl: 2. POST /feedback/dislike (source_id, reason_text)
activate Ctrl

Ctrl -> PG: 3. Lấy metadata bài báo (domain, author, source_type)
Ctrl -> LLM: 4. Prompt chuẩn hóa lý do thành Rule kỹ thuật
activate LLM
LLM --> Ctrl: 5. Rule JSON: {{"negative_domains": ["example.blog"], "min_citations": 10}}
deactivate LLM

Ctrl -> Learner: 6. validate_rule_scope(rule)
activate Learner
Learner -> Learner: 7. Kiểm tra tránh over-filtering (không cấm cả *.com)
Learner -> PG: 8. UPDATE user_preferences ADD rules
deactivate Learner

Ctrl --> UI: 9. 200 OK (Đã ghi nhớ sở thích)
deactivate Ctrl
UI --> User: 10. Thông báo "Hệ thống đã ghi nhớ, phiên sau sẽ tự động hạ ưu tiên"
@enduml
"""

DIAGRAMS["uc13b_seq.puml"] = f"""@startuml
{SKINPARAM_SEQ}
autonumber
title UC-13 (Phần 2): Áp dụng Soft Penalty cho Sở thích ở Phiên sau

control "SearcherNode" as Searcher
control "PreferenceFilter" as Filter
database "PostgreSQL" as PG
entity "Source" as SourceEntity

Searcher -> PG: 1. Lấy user_preferences của tài khoản
PG --> Searcher: 2. Danh sách Negative Rules & Domains
Searcher -> Searcher: 3. Nhận danh sách nguồn thô từ Semantic Scholar & Tavily

loop Cho từng bài báo trong danh sách
  Searcher -> Filter: 4. evaluate_source(source, preferences)
  activate Filter
  alt Khớp Negative Domain hoặc Disliked Pattern
    Filter --> Searcher: 5. Áp dụng Soft Penalty (-30 điểm uy tín)
  else Không vi phạm
    Filter --> Searcher: 6. Giữ nguyên điểm xếp hạng
  end
  deactivate Filter
end

Searcher -> Searcher: 7. Sắp xếp lại thứ tự ưu tiên (Rerank)
Searcher -> SourceEntity: 8. Lấy Top-K nguồn có điểm cao nhất để chuyển sang ReaderNode
@enduml
"""

def main():
    uml_dir = "uml"
    os.makedirs(uml_dir, exist_ok=True)
    
    total = len(DIAGRAMS)
    print(f"Generating {total} PlantUML files into '{uml_dir}/'...")
    for filename, content in DIAGRAMS.items():
        filepath = os.path.join(uml_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content.strip() + "\n")
        print(f"  [+] Wrote {filepath}")
        
    print(f"\nSUCCESS: Generated all {total} PlantUML source files in '{uml_dir}/'.")

if __name__ == "__main__":
    main()
