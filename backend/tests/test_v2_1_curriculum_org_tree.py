"""V2.1 验收测试：课程与开课按组织架构子树分级筛选（校->院->系->专业）、所属路径列、点击详情修改课程、选多班自动合班。"""
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.security import hash_password
from app.db.session import Base, get_db
from app.main import app
from app.models import OrgNode, Semester, StudentCohort, SysUser
from app.org import apply_org_preset


@pytest.fixture()
def client_and_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)

    @event.listens_for(engine, "connect")
    def _pragma(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = SessionLocal()

    def _override_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    yield client, db
    app.dependency_overrides.clear()
    db.close()


def test_v2_1_org_subtree_courses_edit_and_auto_combined_task(client_and_db):
    client, db = client_and_db
    apply_org_preset(db, "single_dept_standalone", clear_existing=True)
    school = db.query(OrgNode).first()
    college = OrgNode(parent_id=school.id, node_code="COL_IT", node_name="信息学院", node_type_code=school.node_type_code, tree_path=f"{school.tree_path}800/", depth=school.depth + 1)
    db.add(college)
    db.flush()
    college.tree_path = f"{school.tree_path}{college.id}/"
    major_a = OrgNode(parent_id=college.id, node_code="MAJ_SE", node_name="软件工程专业", node_type_code=school.node_type_code, tree_path=f"{college.tree_path}901/", depth=college.depth + 1)
    major_b = OrgNode(parent_id=college.id, node_code="MAJ_AI", node_name="人工智能专业", node_type_code=school.node_type_code, tree_path=f"{college.tree_path}902/", depth=college.depth + 1)
    db.add_all([major_a, major_b])
    db.flush()
    major_a.tree_path = f"{college.tree_path}{major_a.id}/"
    major_b.tree_path = f"{college.tree_path}{major_b.id}/"

    sem = Semester(code="2026-1", name="2026秋", total_weeks=18, is_current=True)
    t1 = SysUser(username="t1", real_name="张老师", org_node_id=major_a.id, role_code="TEACHER", password_hash=hash_password("123456"))
    c1 = StudentCohort(org_node_id=major_a.id, cohort_code="SE2401", cohort_name="软工2401", grade_year=2024, student_count=45)
    c2 = StudentCohort(org_node_id=major_a.id, cohort_code="SE2402", cohort_name="软工2402", grade_year=2024, student_count=43)
    db.add_all([sem, t1, c1, c2])
    db.commit()

    # 建两门分属不同专业的课程
    r1 = client.post("/api/v1/curriculum/courses", json={"owner_org_id": major_a.id, "course_code": "SE101", "course_name": "软件工程导论"})
    r2 = client.post("/api/v1/curriculum/courses", json={"owner_org_id": major_b.id, "course_code": "AI101", "course_name": "机器学习基础"})
    assert r1.status_code == 200 and r2.status_code == 200
    assert "软件工程专业" in r1.json()["org_path_label"]

    # 选校级看全部(2门)；选专业A仅看本专业(1门)
    assert len(client.get("/api/v1/curriculum/courses", params={"owner_org_id": school.id}).json()) == 2
    only_a = client.get("/api/v1/curriculum/courses", params={"owner_org_id": major_a.id}).json()
    assert len(only_a) == 1 and only_a[0]["course_code"] == "SE101"

    # 点击课程名修改课程详情
    upd = client.put(f"/api/v1/curriculum/courses/{r1.json()['id']}", json={"course_name": "软件工程导论(升级)", "default_total_hours": 48})
    assert upd.status_code == 200 and upd.json()["course_name"] == "软件工程导论(升级)" and upd.json()["default_total_hours"] == 48

    # 课程匹配班级：先单班，再调班加选第2个班 -> 自动变为合班且总人数自动汇总为 88
    tk = client.post("/api/v1/curriculum/tasks", json={"semester_id": sem.id, "course_id": r1.json()["id"], "teacher_id": t1.id, "cohort_ids": [c1.id]}).json()
    assert tk["is_combined"] is False and tk["total_students"] == 45
    tk2 = client.put(f"/api/v1/curriculum/tasks/{tk['id']}", json={"cohort_ids": [c1.id, c2.id]}).json()
    assert tk2["is_combined"] is True and tk2["total_students"] == 88

    # V2.1.3 课程库集中导入模板下载、批量导入（新增+覆盖更新）与导出验证
    tpl = client.get("/api/v1/curriculum/courses/template")
    assert tpl.status_code == 200 and tpl.content[:4] == b"PK\x03\x04"

    imp1 = client.post(
        f"/api/v1/curriculum/courses/import?default_org_id={major_a.id}",
        files={"file": ("courses.xlsx", tpl.content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp1.status_code == 200 and imp1.json()["created_count"] == 2
    imp2 = client.post(
        f"/api/v1/curriculum/courses/import?default_org_id={major_a.id}",
        files={"file": ("courses.xlsx", tpl.content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp2.status_code == 200 and imp2.json()["updated_count"] == 2

    exp = client.get(f"/api/v1/curriculum/courses/export?owner_org_id={major_a.id}")
    assert exp.status_code == 200 and exp.content[:4] == b"PK\x03\x04"
