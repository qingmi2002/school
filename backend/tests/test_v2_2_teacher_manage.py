"""V2.2 验收测试：教师管理组织树子树筛选、编辑权限/优先级、禁排计数与多课多班学时负荷汇总。"""
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.security import hash_password
from app.db.session import Base, get_db
from app.main import app
from app.models import OrgNode, Semester, StudentCohort, SysUser, TeacherUnavailable, TeachingTask, Timeslot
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


def test_v2_2_teacher_subtree_edit_unavail_and_workload_summary(client_and_db):
    client, db = client_and_db
    apply_org_preset(db, "single_dept_standalone", clear_existing=True)
    school = db.query(OrgNode).first()
    major_a = OrgNode(parent_id=school.id, node_code="MAJ_A", node_name="软件专业", node_type_code=school.node_type_code, tree_path=f"{school.tree_path}901/", depth=school.depth + 1)
    major_b = OrgNode(parent_id=school.id, node_code="MAJ_B", node_name="网络专业", node_type_code=school.node_type_code, tree_path=f"{school.tree_path}902/", depth=school.depth + 1)
    db.add_all([major_a, major_b])
    db.flush()
    major_a.tree_path = f"{school.tree_path}{major_a.id}/"
    major_b.tree_path = f"{school.tree_path}{major_b.id}/"

    sem = Semester(code="2026-1", name="2026秋", total_weeks=18, is_current=True)
    ts1 = Timeslot(org_node_id=None, day_of_week=1, period_index=1, period_name="周一1-2")
    c1 = StudentCohort(org_node_id=major_a.id, cohort_code="SE2401", cohort_name="软工2401", grade_year=2024, student_count=45)
    t1 = SysUser(username="t1", real_name="张老师", org_node_id=major_a.id, role_code="TEACHER", teacher_priority=1, password_hash=hash_password("123456"))
    t2 = SysUser(username="t2", real_name="李老师", org_node_id=major_b.id, role_code="TEACHER", teacher_priority=1, password_hash=hash_password("123456"))
    db.add_all([sem, ts1, c1, t1, t2])
    db.flush()

    db.add(TeacherUnavailable(semester_id=sem.id, teacher_id=t1.id, timeslot_id=ts1.id, constraint_level="HARD"))
    db.add(TeachingTask(semester_id=sem.id, org_node_id=major_a.id, course_code="C1", course_name="Java", course_category="THEORY", teacher_id=t1.id, cohort_ids=[c1.id], weekly_sessions=2, total_hours=32, start_week=1, end_week=16, total_students=45))
    db.commit()

    # 选校级看全部(2位)；选专业A仅看1位且带出路径、禁排数、学时负荷
    assert len(client.get("/api/v1/resources/teachers", params={"org_node_id": school.id}).json()) == 2
    list_a = client.get("/api/v1/resources/teachers", params={"org_node_id": major_a.id}).json()
    assert len(list_a) == 1
    assert "软件专业" in list_a[0]["org_path_label"]
    assert list_a[0]["unavail_count"] == 1
    assert list_a[0]["task_count"] == 1 and list_a[0]["total_semester_hours"] == 64

    # 编辑教师升为教研室主任 + 优先级 3
    upd = client.put(f"/api/v1/resources/teachers/{t1.id}", json={"role_code": "TEACHING_LEAD", "teacher_priority": 3})
    assert upd.status_code == 200 and upd.json()["role_code"] == "TEACHING_LEAD" and upd.json()["teacher_priority"] == 3
