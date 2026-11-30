"""V1.5 + V1.6 + V2.1 课程库、组织树分级联动、点击详情编辑、课程班级自动合班耦合与学期结转 API。"""
from collections import defaultdict
from typing import List, Optional

from io import BytesIO
from urllib.parse import quote
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
import openpyxl
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.security import get_optional_current_user
from app.core.week_mask import build_week_mask, fit_week_mask_to_hours, mask_to_label, mask_to_weeks, weeks_to_mask
from app.db.session import get_db
from app.models import CohortWeekPlan, Course, OrgNode, Semester, StudentCohort, SysUser, TeachingTask
from app.org.rbac import assert_org_subtree_access

router = APIRouter(prefix="/curriculum", tags=["curriculum-and-tasks"])


class CourseCreateIn(BaseModel):
    owner_org_id: Optional[int] = None
    course_code: str
    course_name: str
    course_category: str = "THEORY"
    required_room_type: str = "NORMAL"
    default_weekly_sessions: int = 2
    default_total_hours: int = 32
    allow_combined: bool = True


class CourseUpdateIn(BaseModel):
    owner_org_id: Optional[int] = None
    course_code: Optional[str] = None
    course_name: Optional[str] = None
    course_category: Optional[str] = None
    required_room_type: Optional[str] = None
    default_weekly_sessions: Optional[int] = None
    default_total_hours: Optional[int] = None
    allow_combined: Optional[bool] = None


class TeachingTaskCreateIn(BaseModel):
    semester_id: Optional[int] = None
    org_node_id: Optional[int] = None
    course_id: Optional[int] = None
    course_code: Optional[str] = None
    course_name: Optional[str] = None
    course_category: Optional[str] = None
    required_room_type: Optional[str] = None
    teacher_id: int
    cohort_ids: List[int] = Field(min_length=1)
    weekly_sessions: Optional[int] = None
    total_hours: Optional[int] = None
    prefer_consecutive: bool = False
    week_type: int = 0
    start_week: int = 1
    end_week: int = 18
    total_students: Optional[int] = None
    required_env_tags: List[str] = Field(default_factory=list)


class TeachingTaskUpdateIn(BaseModel):
    teacher_id: Optional[int] = None
    cohort_ids: Optional[List[int]] = None
    required_room_type: Optional[str] = None
    weekly_sessions: Optional[int] = None
    total_hours: Optional[int] = None
    prefer_consecutive: Optional[bool] = None
    start_week: Optional[int] = None
    end_week: Optional[int] = None


class MergeTasksIn(BaseModel):
    task_ids: List[int] = Field(min_length=2)
    teacher_id: Optional[int] = None
    required_room_type: Optional[str] = None


class CloneSemesterTasksIn(BaseModel):
    source_semester_id: int
    target_semester_id: int


def _build_org_helpers(db: Session):
    nodes = db.query(OrgNode).all()
    node_map = {n.id: n for n in nodes}

    def full_label(org_id: Optional[int]) -> str:
        if not org_id or org_id not in node_map:
            return "-"
        parts = []
        cur = node_map.get(org_id)
        seen = set()
        while cur is not None and cur.id not in seen:
            seen.add(cur.id)
            parts.append(cur.node_name)
            cur = node_map.get(cur.parent_id) if cur.parent_id else None
        parts.reverse()
        # 若超过 2 层，去掉最顶层“总校/学校”以保持列表紧凑，仅显示 院/系/专业
        if len(parts) >= 3:
            return " / ".join(parts[1:])
        return " / ".join(parts)

    def subtree_ids(root_org_id: int) -> set[int]:
        root = node_map.get(root_org_id)
        if root is None:
            return {root_org_id}
        prefix = root.tree_path
        return {n.id for n in nodes if n.tree_path.startswith(prefix)}

    return node_map, full_label, subtree_ids


def _get_union_blocked_mask(db: Session, semester_id: int, cohort_ids: List[int]) -> int:
    if not cohort_ids:
        return 0
    rows = (
        db.query(CohortWeekPlan)
        .filter(
            CohortWeekPlan.semester_id == semester_id,
            CohortWeekPlan.cohort_id.in_(cohort_ids),
            CohortWeekPlan.week_mode != "REGULAR",
        )
        .all()
    )
    return weeks_to_mask([r.week_no for r in rows])


def _serialize_course(c: Course, full_label) -> dict:
    return {
        "id": c.id,
        "owner_org_id": c.owner_org_id,
        "org_path_label": full_label(c.owner_org_id),
        "course_code": c.course_code,
        "course_name": c.course_name,
        "course_category": c.course_category,
        "required_room_type": c.required_room_type,
        "default_weekly_sessions": c.default_weekly_sessions,
        "default_total_hours": int(getattr(c, "default_total_hours", 32) or 32),
        "allow_combined": c.allow_combined,
    }


def _serialize_task(t: TeachingTask, teacher_map: dict, cohort_map: dict, full_label) -> dict:
    cids = list(t.cohort_ids or [])
    c_names = [cohort_map[cid].cohort_name for cid in cids if cid in cohort_map]
    teacher = teacher_map.get(t.teacher_id)
    eff_mask = t.week_mask if t.week_mask is not None else build_week_mask(t.start_week, t.end_week, t.week_type)
    eff_weeks = len(mask_to_weeks(eff_mask))
    planned_actual_hours = eff_weeks * int(t.weekly_sessions or 1) * 2
    target_hours = getattr(t, "total_hours", None)
    return {
        "id": t.id,
        "semester_id": t.semester_id,
        "org_node_id": t.org_node_id,
        "org_path_label": full_label(t.org_node_id),
        "course_id": t.course_id,
        "course_code": t.course_code,
        "course_name": t.course_name,
        "course_category": t.course_category,
        "required_room_type": t.required_room_type,
        "teacher_id": t.teacher_id,
        "teacher_name": teacher.real_name if teacher else f"教师#{t.teacher_id}",
        "cohort_ids": cids,
        "cohort_names": c_names,
        "is_combined": len(cids) >= 2,
        "weekly_sessions": t.weekly_sessions,
        "total_hours": target_hours,
        "planned_actual_hours": planned_actual_hours,
        "hours_sufficient": (target_hours is None) or (planned_actual_hours >= target_hours),
        "effective_weeks_label": mask_to_label(eff_mask),
        "prefer_consecutive": bool(getattr(t, "prefer_consecutive", False)),
        "week_type": t.week_type,
        "start_week": t.start_week,
        "end_week": t.end_week,
        "total_students": t.total_students,
        "is_locked": t.is_locked,
    }


@router.get("/courses")
def list_courses(
    owner_org_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    """V2.1.2 支持按组织架构子树分级筛选；若老库 course 表为空则自动从已有教学任务同步生成课程库。"""
    _, full_label, subtree_ids = _build_org_helpers(db)
    if db.query(Course).count() == 0:
        existing_tasks = db.query(TeachingTask).all()
        seen_codes: dict[str, Course] = {}
        for t in existing_tasks:
            code = (t.course_code or "").strip()
            if not code:
                continue
            if code not in seen_codes:
                c = Course(
                    owner_org_id=t.org_node_id,
                    course_code=code,
                    course_name=t.course_name,
                    course_category=t.course_category or "THEORY",
                    required_room_type=t.required_room_type or "NORMAL",
                    default_weekly_sessions=t.weekly_sessions or 2,
                    default_total_hours=int(getattr(t, "total_hours", None) or (t.weekly_sessions or 2) * 16),
                    allow_combined=True,
                    is_active=True,
                )
                db.add(c)
                db.flush()
                seen_codes[code] = c
            if t.course_id is None:
                t.course_id = seen_codes[code].id
        if seen_codes:
            db.commit()
    q = db.query(Course).filter(Course.is_active.is_(True))
    if owner_org_id is not None:
        q = q.filter(Course.owner_org_id.in_(subtree_ids(owner_org_id)))
    rows = q.order_by(Course.owner_org_id, Course.course_code).all()
    return [_serialize_course(c, full_label) for c in rows]


@router.post("/courses")
def create_course(
    payload: CourseCreateIn,
    db: Session = Depends(get_db),
    current_user: Optional[SysUser] = Depends(get_optional_current_user),
):
    exists = db.query(Course).filter(Course.course_code == payload.course_code.strip()).first()
    if exists:
        raise HTTPException(status_code=400, detail=f"课程代码 {payload.course_code} 已存在")
    org_id = payload.owner_org_id
    if org_id is None:
        first_org = db.query(OrgNode).filter(OrgNode.is_active.is_(True)).order_by(OrgNode.id).first()
        if first_org is None:
            raise HTTPException(status_code=400, detail="请先创建组织节点")
        org_id = first_org.id
    assert_org_subtree_access(db, current_user, org_id)
    row = Course(
        owner_org_id=org_id,
        course_code=payload.course_code.strip(),
        course_name=payload.course_name.strip(),
        course_category=payload.course_category,
        required_room_type=payload.required_room_type,
        default_weekly_sessions=payload.default_weekly_sessions,
        default_total_hours=payload.default_total_hours,
        allow_combined=payload.allow_combined,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    _, full_label, _ = _build_org_helpers(db)
    return _serialize_course(row, full_label)


@router.put("/courses/{course_id}")
def update_course(
    course_id: int,
    payload: CourseUpdateIn,
    db: Session = Depends(get_db),
    current_user: Optional[SysUser] = Depends(get_optional_current_user),
):
    """V2.1 点击课程名称查看详情并就地修改课程全部属性。"""
    row = db.query(Course).filter(Course.id == course_id, Course.is_active.is_(True)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="课程不存在")
    assert_org_subtree_access(db, current_user, row.owner_org_id)
    data = payload.model_dump(exclude_unset=True)
    if "owner_org_id" in data and data["owner_org_id"] is not None:
        assert_org_subtree_access(db, current_user, data["owner_org_id"])
    for k, v in data.items():
        if v is not None:
            setattr(row, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    db.refresh(row)
    _, full_label, _ = _build_org_helpers(db)
    return _serialize_course(row, full_label)


@router.delete("/courses/{course_id}")
def delete_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[SysUser] = Depends(get_optional_current_user),
):
    row = db.query(Course).filter(Course.id == course_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="课程不存在")
    assert_org_subtree_access(db, current_user, row.owner_org_id)
    row.is_active = False
    db.commit()
    return {"deleted": True, "id": course_id}


@router.get("/tasks")
def list_teaching_tasks(
    semester_id: Optional[int] = Query(None),
    org_node_id: Optional[int] = Query(None),
    cohort_id: Optional[int] = Query(None),
    teacher_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    """V2.1 支持按组织架构子树分级筛选开课任务。"""
    _, full_label, subtree_ids = _build_org_helpers(db)
    q = db.query(TeachingTask)
    if semester_id is not None:
        q = q.filter(TeachingTask.semester_id == semester_id)
    if org_node_id is not None:
        q = q.filter(TeachingTask.org_node_id.in_(subtree_ids(org_node_id)))
    if teacher_id is not None:
        q = q.filter(TeachingTask.teacher_id == teacher_id)
    rows = q.order_by(TeachingTask.id.desc()).all()
    if cohort_id is not None:
        rows = [r for r in rows if cohort_id in (r.cohort_ids or [])]

    teacher_map = {u.id: u for u in db.query(SysUser).all()}
    cohort_map = {c.id: c for c in db.query(StudentCohort).all()}
    return [_serialize_task(r, teacher_map, cohort_map, full_label) for r in rows]


@router.post("/tasks")
def create_teaching_task(
    payload: TeachingTaskCreateIn,
    db: Session = Depends(get_db),
    current_user: Optional[SysUser] = Depends(get_optional_current_user),
):
    sem = (
        db.query(Semester).filter(Semester.id == payload.semester_id).first()
        if payload.semester_id
        else db.query(Semester).filter(Semester.is_current.is_(True)).first() or db.query(Semester).first()
    )
    if sem is None:
        raise HTTPException(status_code=400, detail="请先创建学期")

    teacher = db.query(SysUser).filter(SysUser.id == payload.teacher_id).first()
    if teacher is None:
        raise HTTPException(status_code=404, detail="任课教师不存在")

    cohorts = db.query(StudentCohort).filter(StudentCohort.id.in_(payload.cohort_ids)).all()
    if len(cohorts) != len(set(payload.cohort_ids)):
        raise HTTPException(status_code=400, detail="包含无效的班级 ID")

    course = db.query(Course).filter(Course.id == payload.course_id).first() if payload.course_id else None
    if course and len(set(payload.cohort_ids)) >= 2 and not course.allow_combined:
        raise HTTPException(status_code=400, detail=f"课程《{course.course_name}》设置为不允许合班上课")

    course_code = payload.course_code or (course.course_code if course else None)
    course_name = payload.course_name or (course.course_name if course else None)
    if not course_code or not course_name:
        raise HTTPException(status_code=400, detail="请先选择课程或填写课程代码与名称")

    course_category = payload.course_category or (course.course_category if course else "THEORY")
    required_room_type = payload.required_room_type or (course.required_room_type if course else None)
    weekly_sessions = payload.weekly_sessions or (course.default_weekly_sessions if course else 2)
    target_hours = payload.total_hours if payload.total_hours is not None else (
        int(getattr(course, "default_total_hours", 32) or 32) if course else None
    )
    auto_students = sum(int(c.student_count or 40) for c in cohorts)
    total_students = payload.total_students if payload.total_students is not None else auto_students
    org_node_id = payload.org_node_id or (course.owner_org_id if course else cohorts[0].org_node_id)
    sorted_cids = sorted(set(payload.cohort_ids))

    assert_org_subtree_access(db, current_user, org_node_id)
    blocked_mask = _get_union_blocked_mask(db, sem.id, sorted_cids)
    eff_mask, _, _ = fit_week_mask_to_hours(
        payload.start_week, payload.end_week, payload.week_type, blocked_mask, target_hours, weekly_sessions
    )

    task = TeachingTask(
        semester_id=sem.id,
        org_node_id=org_node_id,
        course_id=course.id if course else None,
        course_code=course_code,
        course_name=course_name,
        course_category=course_category,
        required_room_type=required_room_type,
        teacher_id=teacher.id,
        cohort_ids=sorted_cids,
        weekly_sessions=weekly_sessions,
        total_hours=target_hours,
        prefer_consecutive=payload.prefer_consecutive,
        week_type=payload.week_type,
        start_week=payload.start_week,
        end_week=payload.end_week,
        week_mask=eff_mask,
        total_students=total_students,
        required_env_tags=payload.required_env_tags,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    _, full_label, _ = _build_org_helpers(db)
    return _serialize_task(task, {teacher.id: teacher}, {c.id: c for c in cohorts}, full_label)


@router.put("/tasks/{task_id}")
def update_teaching_task(
    task_id: int,
    payload: TeachingTaskUpdateIn,
    db: Session = Depends(get_db),
    current_user: Optional[SysUser] = Depends(get_optional_current_user),
):
    """V2.1 修改开课任务的匹配班级/教师/总学时（选多个班自动合班并重算人数与实训周顺延）。"""
    task = db.query(TeachingTask).filter(TeachingTask.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="教学任务不存在")
    assert_org_subtree_access(db, current_user, task.org_node_id)

    data = payload.model_dump(exclude_unset=True)
    if "cohort_ids" in data and data["cohort_ids"]:
        sorted_cids = sorted(set(data["cohort_ids"]))
        cohorts = db.query(StudentCohort).filter(StudentCohort.id.in_(sorted_cids)).all()
        if len(cohorts) != len(sorted_cids):
            raise HTTPException(status_code=400, detail="包含无效的班级 ID")
        task.cohort_ids = sorted_cids
        task.total_students = sum(int(c.student_count or 40) for c in cohorts)
    for field in ("teacher_id", "required_room_type", "weekly_sessions", "total_hours", "prefer_consecutive", "start_week", "end_week"):
        if field in data and data[field] is not None:
            setattr(task, field, data[field])

    blocked_mask = _get_union_blocked_mask(db, task.semester_id, list(task.cohort_ids or []))
    eff_mask, _, _ = fit_week_mask_to_hours(
        task.start_week, task.end_week, task.week_type, blocked_mask, task.total_hours, task.weekly_sessions
    )
    task.week_mask = eff_mask
    db.commit()
    db.refresh(task)

    _, full_label, _ = _build_org_helpers(db)
    teacher_map = {u.id: u for u in db.query(SysUser).filter(SysUser.id == task.teacher_id).all()}
    cohort_map = {c.id: c for c in db.query(StudentCohort).filter(StudentCohort.id.in_(task.cohort_ids or [])).all()}
    return _serialize_task(task, teacher_map, cohort_map, full_label)


@router.post("/tasks/merge")
def merge_tasks_into_combined(payload: MergeTasksIn, db: Session = Depends(get_db)):
    tasks = db.query(TeachingTask).filter(TeachingTask.id.in_(payload.task_ids)).all()
    if len(tasks) < 2:
        raise HTTPException(status_code=400, detail="请至少选择 2 条教学任务进行合班")
    if len({t.course_code for t in tasks}) > 1:
        raise HTTPException(status_code=400, detail="只能对同一门课程的任务执行合班合并")

    base = tasks[0]
    merged_cohorts = sorted({cid for t in tasks for cid in (t.cohort_ids or [])})
    cohort_rows = db.query(StudentCohort).filter(StudentCohort.id.in_(merged_cohorts)).all()
    base.cohort_ids = merged_cohorts
    base.total_students = sum(int(c.student_count or 40) for c in cohort_rows)
    if payload.teacher_id is not None:
        base.teacher_id = payload.teacher_id
    if payload.required_room_type is not None:
        base.required_room_type = payload.required_room_type

    blocked_mask = _get_union_blocked_mask(db, base.semester_id, merged_cohorts)
    eff_mask, _, _ = fit_week_mask_to_hours(
        base.start_week, base.end_week, base.week_type, blocked_mask, base.total_hours, base.weekly_sessions
    )
    base.week_mask = eff_mask

    for extra in tasks[1:]:
        db.delete(extra)
    db.commit()
    db.refresh(base)
    _, full_label, _ = _build_org_helpers(db)
    teacher_map = {u.id: u for u in db.query(SysUser).filter(SysUser.id == base.teacher_id).all()}
    return _serialize_task(base, teacher_map, {c.id: c for c in cohort_rows}, full_label)


@router.delete("/tasks/{task_id}")
def delete_teaching_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[SysUser] = Depends(get_optional_current_user),
):
    row = db.query(TeachingTask).filter(TeachingTask.id == task_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="教学任务不存在")
    assert_org_subtree_access(db, current_user, row.org_node_id)
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": task_id}


@router.get("/teacher-workload")
def get_teacher_workload(semester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    q = db.query(TeachingTask)
    if semester_id is not None:
        q = q.filter(TeachingTask.semester_id == semester_id)
    tasks = q.all()
    teacher_map = {u.id: u for u in db.query(SysUser).all()}
    cohort_map = {c.id: c for c in db.query(StudentCohort).all()}

    grouped = defaultdict(list)
    for t in tasks:
        grouped[t.teacher_id].append(t)

    result = []
    for tid, t_list in grouped.items():
        u = teacher_map.get(tid)
        courses = sorted({f"{t.course_name}({t.course_code})" for t in t_list})
        cohorts = sorted({cohort_map[cid].cohort_name for t in t_list for cid in (t.cohort_ids or []) if cid in cohort_map})
        total_sem_hours = 0
        for t in t_list:
            eff_mask = t.week_mask if t.week_mask is not None else build_week_mask(t.start_week, t.end_week, t.week_type)
            total_sem_hours += len(mask_to_weeks(eff_mask)) * int(t.weekly_sessions or 1) * 2
        result.append(
            {
                "teacher_id": tid,
                "teacher_name": u.real_name if u else f"教师#{tid}",
                "role_code": u.role_code if u else "TEACHER",
                "teacher_priority": int(getattr(u, "teacher_priority", 1) or 1) if u else 1,
                "task_count": len(t_list),
                "combined_task_count": sum(1 for t in t_list if len(t.cohort_ids or []) >= 2),
                "total_weekly_sessions": sum(int(t.weekly_sessions or 0) for t in t_list),
                "total_semester_hours": total_sem_hours,
                "courses": courses,
                "cohorts": cohorts,
            }
        )
    result.sort(key=lambda x: (-x["total_semester_hours"], -x["total_weekly_sessions"], x["teacher_id"]))
    return result


@router.post("/tasks/clone-semester")
def clone_semester_tasks(
    payload: CloneSemesterTasksIn,
    db: Session = Depends(get_db),
    current_user: Optional[SysUser] = Depends(get_optional_current_user),
):
    if payload.source_semester_id == payload.target_semester_id:
        raise HTTPException(status_code=400, detail="源学期与目标学期不能相同")
    target_sem = db.query(Semester).filter(Semester.id == payload.target_semester_id).first()
    if target_sem is None:
        raise HTTPException(status_code=404, detail="目标学期不存在")

    src_tasks = db.query(TeachingTask).filter(TeachingTask.semester_id == payload.source_semester_id).all()
    existing_keys = {
        (t.course_code, t.teacher_id, tuple(sorted(t.cohort_ids or [])))
        for t in db.query(TeachingTask).filter(TeachingTask.semester_id == payload.target_semester_id).all()
    }
    cloned = 0
    skipped = 0
    for st in src_tasks:
        if current_user is not None and current_user.role_code != "SUPER_ADMIN":
            try:
                assert_org_subtree_access(db, current_user, st.org_node_id)
            except HTTPException:
                skipped += 1
                continue
        cids = sorted(st.cohort_ids or [])
        key = (st.course_code, st.teacher_id, tuple(cids))
        if key in existing_keys:
            skipped += 1
            continue
        blocked_mask = _get_union_blocked_mask(db, target_sem.id, cids)
        eff_mask, _, _ = fit_week_mask_to_hours(
            st.start_week, st.end_week, st.week_type, blocked_mask, st.total_hours, st.weekly_sessions
        )
        db.add(
            TeachingTask(
                semester_id=target_sem.id,
                org_node_id=st.org_node_id,
                course_id=st.course_id,
                course_code=st.course_code,
                course_name=st.course_name,
                course_category=st.course_category,
                course_level=st.course_level,
                required_room_type=st.required_room_type,
                teacher_id=st.teacher_id,
                cohort_ids=cids,
                weekly_sessions=st.weekly_sessions,
                total_hours=st.total_hours,
                prefer_consecutive=st.prefer_consecutive,
                week_type=st.week_type,
                start_week=st.start_week,
                end_week=st.end_week,
                week_mask=eff_mask,
                total_students=st.total_students,
                required_env_tags=list(st.required_env_tags or []),
                is_locked=False,
            )
        )
        existing_keys.add(key)
        cloned += 1
    db.commit()
    return {"cloned_count": cloned, "skipped_count": skipped, "target_semester_id": target_sem.id}


@router.get("/courses/template")
def download_courses_import_template():
    """V2.1.3 下载课程库集中导入标准 Excel 模板。"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "课程库导入模板"
    ws.append([
        "课程代码*", "课程名称*", "所属院系/专业(编码或名称，留空默认当前节点)",
        "课程类别(THEORY/LAB/MIXED)", "默认教室类型(NORMAL/LECTURE_HALL/COMPUTER_LAB/NETWORK_LAB/TRAINING_ROOM)",
        "默认总学时", "默认周节次", "允许合班(是/否)",
    ])
    ws.append(["CS201", "数据结构", "软件工程专业", "THEORY", "NORMAL", 48, 2, "是"])
    ws.append(["CS202", "Python程序设计上机", "软件工程专业", "LAB", "COMPUTER_LAB", 32, 2, "否"])
    buf = BytesIO()
    wb.save(buf)
    fname = quote("课程库批量导入模板.xlsx")
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{fname}"},
    )


@router.get("/courses/export")
def export_courses_excel(
    owner_org_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    """V2.1.3 按当前选中组织子树导出课程库 Excel。"""
    _, full_label, subtree_ids = _build_org_helpers(db)
    q = db.query(Course).filter(Course.is_active.is_(True))
    if owner_org_id is not None:
        q = q.filter(Course.owner_org_id.in_(subtree_ids(owner_org_id)))
    rows = q.order_by(Course.owner_org_id, Course.course_code).all()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "课程库导出"
    ws.append(["课程代码", "课程名称", "所属院/系/专业", "课程类别", "默认教室类型", "默认总学时", "默认周节次", "允许合班"])
    for c in rows:
        ws.append([
            c.course_code,
            c.course_name,
            full_label(c.owner_org_id),
            c.course_category,
            c.required_room_type,
            int(getattr(c, "default_total_hours", 32) or 32),
            c.default_weekly_sessions,
            "是" if c.allow_combined else "否",
        ])
    buf = BytesIO()
    wb.save(buf)
    fname = quote("课程库导出.xlsx")
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{fname}"},
    )


@router.post("/courses/import")
async def import_courses_excel(
    file: UploadFile = File(...),
    default_org_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: Optional[SysUser] = Depends(get_optional_current_user),
):
    """V2.1.3 课程库 Excel 集中批量导入（自动识别组织编码/名称、同代码幂等更新、逐行错误提示）。"""
    raw = await file.read()
    if file.filename and not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="仅支持上传 .xlsx 格式文件")
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="上传文件超过 10MB 限制")
    if len(raw) < 4 or raw[:4] != b"PK\x03\x04":
        raise HTTPException(status_code=400, detail="文件内容不是合法的 .xlsx 文档")

    wb = openpyxl.load_workbook(BytesIO(raw), data_only=True)
    ws = wb.active
    nodes = db.query(OrgNode).filter(OrgNode.is_active.is_(True)).all()
    by_code = {n.node_code.strip(): n.id for n in nodes}
    by_name = {n.node_name.strip(): n.id for n in nodes}
    fallback_org = default_org_id or (nodes[0].id if nodes else None)
    if fallback_org is None:
        raise HTTPException(status_code=400, detail="请先初始化组织架构节点")

    valid_cats = {"THEORY", "LAB", "MIXED"}
    valid_rooms = {"NORMAL", "LECTURE_HALL", "COMPUTER_LAB", "NETWORK_LAB", "TRAINING_ROOM", "SPORTS"}
    created = 0
    updated = 0
    errors: list[str] = []

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not row or not any(row):
            continue
        code = str(row[0] or "").strip()
        name = str(row[1] or "").strip()
        if not code or not name:
            errors.append(f"第 {row_idx} 行缺少课程代码或课程名称，已跳过")
            continue

        org_hint = str(row[2] or "").strip() if len(row) > 2 else ""
        org_id = by_code.get(org_hint) or by_name.get(org_hint) or fallback_org
        try:
            assert_org_subtree_access(db, current_user, org_id)
        except HTTPException:
            errors.append(f"第 {row_idx} 行课程 {code} 所属组织无权操作，已跳过")
            continue

        cat = str(row[3] or "THEORY").strip().upper() if len(row) > 3 else "THEORY"
        if cat not in valid_cats:
            cat = "THEORY"
        rtype = str(row[4] or "NORMAL").strip().upper() if len(row) > 4 else "NORMAL"
        if rtype not in valid_rooms:
            rtype = "NORMAL"
        try:
            total_hours = int(row[5]) if len(row) > 5 and row[5] not in (None, "") else 32
        except (TypeError, ValueError):
            total_hours = 32
        try:
            weekly = int(row[6]) if len(row) > 6 and row[6] not in (None, "") else 2
        except (TypeError, ValueError):
            weekly = 2
        allow_raw = str(row[7] if len(row) > 7 and row[7] is not None else "是").strip().lower()
        allow_combined = allow_raw not in ("否", "false", "0", "no", "仅单班")

        existing = db.query(Course).filter(Course.course_code == code).first()
        if existing:
            existing.owner_org_id = org_id
            existing.course_name = name
            existing.course_category = cat
            existing.required_room_type = rtype
            existing.default_total_hours = total_hours
            existing.default_weekly_sessions = weekly
            existing.allow_combined = allow_combined
            existing.is_active = True
            updated += 1
        else:
            db.add(
                Course(
                    owner_org_id=org_id,
                    course_code=code,
                    course_name=name,
                    course_category=cat,
                    required_room_type=rtype,
                    default_total_hours=total_hours,
                    default_weekly_sessions=weekly,
                    allow_combined=allow_combined,
                    is_active=True,
                )
            )
            created += 1

    db.commit()
    return {"created_count": created, "updated_count": updated, "error_count": len(errors), "errors": errors[:20]}
