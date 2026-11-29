import axios from "axios";

export const apiClient = axios.create({
  baseURL: "/api/v1",
  timeout: 15000,
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("ss_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export type ConstraintLevel = "HARD" | "SOFT";
export type SharingPolicy = "EXCLUSIVE" | "IDLE_BORROW" | "PUBLIC_POOL";

export interface UserProfile {
  id: number;
  username: string;
  real_name: string;
  role_code: string;
  role_label: string;
  org_node_id: number;
  org_node_name: string;
  tree_path: string;
  cohort_id?: number | null;
  cohort_name?: string | null;
  permissions: string[];
  managed_nodes?: Array<{ org_node_id: number; org_node_name: string; title_name: string; permission_level: string }>;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  must_change_password?: boolean;
  user: UserProfile;
}

export interface OrgNodeTreeItem {
  id: number;
  parent_id: number | null;
  node_code: string;
  node_name: string;
  node_type_code: string;
  tree_path: string;
  depth: number;
  is_scheduling_unit: boolean;
  is_public_provider: boolean;
  has_student_cohort: boolean;
  has_room_pool: boolean;
  is_campus_boundary: boolean;
  is_summary_node: boolean;
  allow_custom_timeslot: boolean;
  resolved_campus_id?: number | null;
  children: OrgNodeTreeItem[];
}

export interface PersonalCourseCard {
  course_code: string;
  course_name: string;
  day_of_week: number;
  period_index: number;
  period_name: string;
  room_code: string;
  building: string;
  teacher_name: string;
  cohort_names: string[];
  week_type: number;
  effective_weeks_label: string;
  is_public_lock: boolean;
}

export interface PersonalSchedule {
  owner_type: string;
  owner_name: string;
  sub_title: string;
  plan_id: number | null;
  block_week_notices: string[];
  cards: PersonalCourseCard[];
}

export interface VersionInfo {
  current_version: string;
  latest_version: string;
  has_update: boolean;
  check_status: string;
  release_url: string;
  release_notes: string;
  linux_upgrade_cmd: string;
  nas_upgrade_tip: string;
}

export interface TeacherUnavailableSlotPayload {
  timeslot_id: number;
  constraint_level: ConstraintLevel;
  reason?: string;
  week_mask?: number;
}

export interface RoomRuleItem {
  id: number;
  classroom_id: number;
  course_code: string | null;
  course_category: string | null;
  rule_type: "ALLOW" | "DENY";
  priority: number;
}

export interface RoomWithRules {
  id: number;
  room_code: string;
  building: string;
  owner_org_id: number;
  capacity: number;
  room_type: string;
  env_tags: string[];
  sharing_policy: SharingPolicy;
  rules: RoomRuleItem[];
}

export interface MatrixEntityOption {
  id: number;
  label: string;
  sub_label?: string;
}

export interface MatrixCard {
  detail_id: number;
  task_id: number;
  timeslot_id: number;
  day_of_week: number;
  period_index: number;
  classroom_id: number;
  room_code: string;
  course_code: string;
  course_name: string;
  course_category: string;
  teacher_id: number;
  teacher_name: string;
  cohort_ids: number[];
  cohort_names: string[];
  week_type: number;
  is_locked: boolean;
  is_manual_adjusted: boolean;
  lock_source?: string;
}

export interface UnscheduledItem {
  task_id: number;
  course_code: string;
  course_name: string;
  teacher_name: string;
  weekly_sessions: number;
  scheduled_sessions: number;
  reason: string;
}

export interface WorkbenchView {
  plan_id: number;
  plan_name: string;
  semester_id: number;
  org_node_id: number;
  run_mode: string;
  cohorts: MatrixEntityOption[];
  teachers: MatrixEntityOption[];
  rooms: MatrixEntityOption[];
  cards: MatrixCard[];
  unscheduled: UnscheduledItem[];
}

export interface SlotLightResult {
  target_timeslot_id: number;
  target_classroom_id: number;
  light: "GREEN" | "YELLOW" | "RED";
  allowed: boolean;
  elapsed_ms: number;
  hard_conflicts: string[];
  soft_warnings: string[];
}

export interface HealthCheckIssue {
  issue_type: string;
  severity: "ERROR" | "WARNING";
  message: string;
  detail_ids: number[];
}

export interface HealthCheckReport {
  semester_id: number;
  scope: "SINGLE_DEPT" | "SCHOOL_WIDE";
  passed: boolean;
  total_checked_sessions: number;
  conflict_count: number;
  elapsed_ms: number;
  issues: HealthCheckIssue[];
}

export async function loginApi(username: string, password: string): Promise<LoginResponse> {
  const { data } = await apiClient.post<LoginResponse>("/auth/login", { username, password });
  return data;
}

export async function fetchMeApi(): Promise<UserProfile> {
  const { data } = await apiClient.get<UserProfile>("/auth/me");
  return data;
}

export async function fetchScopedUsers(): Promise<UserProfile[]> {
  const { data } = await apiClient.get<UserProfile[]>("/auth/users");
  return data;
}

export async function fetchMySchedule(): Promise<PersonalSchedule> {
  const { data } = await apiClient.get<PersonalSchedule>("/auth/my-schedule");
  return data;
}

export async function fetchOrgTree(): Promise<OrgNodeTreeItem[]> {
  const { data } = await apiClient.get<OrgNodeTreeItem[]>("/org/tree");
  return data;
}

export async function updateOrgNodeFlags(nodeId: number, flags: Record<string, boolean>) {
  const { data } = await apiClient.patch(`/org/nodes/${nodeId}/flags`, flags);
  return data;
}

export async function fetchSystemVersion(force = false): Promise<VersionInfo> {
  const { data } = await apiClient.get<VersionInfo>("/system/version", { params: { force } });
  return data;
}

export async function saveTeacherUnavailableGrid(
  semesterId: number,
  teacherId: number,
  slots: TeacherUnavailableSlotPayload[]
) {
  const { data } = await apiClient.put("/constraints/teacher-unavailable", {
    semester_id: semesterId,
    teacher_id: teacherId,
    slots,
  });
  return data;
}

export async function fetchRoomsWithRules(): Promise<RoomWithRules[]> {
  const { data } = await apiClient.get<RoomWithRules[]>("/constraints/rooms");
  return data;
}

export async function updateRoomPolicy(roomId: number, sharingPolicy: SharingPolicy, envTags: string[]) {
  const { data } = await apiClient.patch(`/constraints/rooms/${roomId}/policy`, {
    sharing_policy: sharingPolicy,
    env_tags: envTags,
  });
  return data;
}

export async function addRoomRule(payload: {
  classroom_id: number;
  course_code?: string;
  course_category?: "THEORY" | "LAB" | "MIXED";
  rule_type: "ALLOW" | "DENY";
}) {
  const { data } = await apiClient.post<RoomRuleItem>("/constraints/room-rules", payload);
  return data;
}

export async function removeRoomRule(ruleId: number) {
  await apiClient.delete(`/constraints/room-rules/${ruleId}`);
}

export async function fetchWorkbenchView(planId: number): Promise<WorkbenchView> {
  const { data } = await apiClient.get<WorkbenchView>(`/workbench/plans/${planId}`);
  return data;
}

export async function fetchMatrixLights(payload: {
  plan_id: number;
  detail_id: number;
  target_classroom_id: number;
  scope: "SINGLE_DEPT" | "SCHOOL_WIDE";
}) {
  const { data } = await apiClient.post<{ elapsed_ms: number; slots: Record<number, SlotLightResult> }>(
    "/validator/matrix-lights",
    payload
  );
  return data;
}

export async function applyDragMove(payload: {
  plan_id: number;
  detail_id: number;
  target_timeslot_id: number;
  target_classroom_id: number;
  scope: "SINGLE_DEPT" | "SCHOOL_WIDE";
}) {
  const { data } = await apiClient.post<SlotLightResult>("/validator/drag-apply", payload);
  return data;
}

export async function runHealthCheck(semesterId: number, scope: "SINGLE_DEPT" | "SCHOOL_WIDE"): Promise<HealthCheckReport> {
  const { data } = await apiClient.get<HealthCheckReport>("/validator/health-check", {
    params: { semester_id: semesterId, scope },
  });
  return data;
}

export async function triggerArchivePlan(planId: number, vendor: string) {
  const { data } = await apiClient.post(`/export/plans/${planId}/archive`, null, { params: { vendor } });
  return data;
}

export interface CourseItem {
  id: number;
  owner_org_id: number;
  org_path_label?: string;
  course_code: string;
  course_name: string;
  course_category: string;
  required_room_type: string;
  default_weekly_sessions: number;
  default_total_hours: number;
  allow_combined: boolean;
}

export interface TeachingTaskItem {
  id: number;
  semester_id: number;
  org_node_id: number;
  org_path_label?: string;
  course_id?: number | null;
  course_code: string;
  course_name: string;
  course_category: string;
  required_room_type?: string | null;
  teacher_id: number;
  teacher_name: string;
  cohort_ids: number[];
  cohort_names: string[];
  is_combined: boolean;
  weekly_sessions: number;
  total_hours?: number | null;
  planned_actual_hours?: number;
  hours_sufficient?: boolean;
  effective_weeks_label?: string;
  prefer_consecutive?: boolean;
  week_type: number;
  start_week: number;
  end_week: number;
  total_students: number;
  is_locked: boolean;
}

export interface TeacherWorkloadItem {
  teacher_id: number;
  teacher_name: string;
  role_code: string;
  teacher_priority: number;
  task_count: number;
  combined_task_count: number;
  total_weekly_sessions: number;
  total_semester_hours: number;
  courses: string[];
  cohorts: string[];
}

export async function fetchCourses(ownerOrgId?: number): Promise<CourseItem[]> {
  const { data } = await apiClient.get<CourseItem[]>("/curriculum/courses", { params: ownerOrgId ? { owner_org_id: ownerOrgId } : undefined });
  return data;
}

export async function createCourse(payload: {
  owner_org_id?: number;
  course_code: string;
  course_name: string;
  course_category: string;
  required_room_type: string;
  default_weekly_sessions: number;
  default_total_hours?: number;
  allow_combined: boolean;
}): Promise<CourseItem> {
  const { data } = await apiClient.post<CourseItem>("/curriculum/courses", payload);
  return data;
}

export async function deleteCourse(courseId: number) {
  await apiClient.delete(`/curriculum/courses/${courseId}`);
}

export async function fetchTeachingTasks(params?: {
  semester_id?: number;
  org_node_id?: number;
  cohort_id?: number;
  teacher_id?: number;
}): Promise<TeachingTaskItem[]> {
  const { data } = await apiClient.get<TeachingTaskItem[]>("/curriculum/tasks", { params });
  return data;
}

export async function createTeachingTask(payload: {
  semester_id?: number;
  course_id: number;
  teacher_id: number;
  cohort_ids: number[];
  required_room_type?: string;
  weekly_sessions?: number;
  total_hours?: number;
  prefer_consecutive?: boolean;
  week_type?: number;
  start_week?: number;
  end_week?: number;
}): Promise<TeachingTaskItem> {
  const { data } = await apiClient.post<TeachingTaskItem>("/curriculum/tasks", payload);
  return data;
}

export async function mergeTeachingTasks(taskIds: number[]): Promise<TeachingTaskItem> {
  const { data } = await apiClient.post<TeachingTaskItem>("/curriculum/tasks/merge", { task_ids: taskIds });
  return data;
}

export async function deleteTeachingTask(taskId: number) {
  await apiClient.delete(`/curriculum/tasks/${taskId}`);
}

export async function fetchTeacherWorkload(semesterId?: number): Promise<TeacherWorkloadItem[]> {
  const { data } = await apiClient.get<TeacherWorkloadItem[]>("/curriculum/teacher-workload", {
    params: semesterId ? { semester_id: semesterId } : undefined,
  });
  return data;
}

export async function fetchTeacherUnavailWindow(): Promise<{ is_open: boolean }> {
  const { data } = await apiClient.get<{ is_open: boolean }>("/constraints/teacher-unavail-window");
  return data;
}

export async function setTeacherUnavailWindow(isOpen: boolean): Promise<{ is_open: boolean }> {
  const { data } = await apiClient.put<{ is_open: boolean }>("/constraints/teacher-unavail-window", {
    is_open: isOpen,
  });
  return data;
}

export async function triggerOneClickSolve(payload: {
  semester_id?: number;
  org_node_id?: number;
  run_mode?: "SINGLE_DEPT" | "SCHOOL_WIDE";
}) {
  const { data } = await apiClient.post<{
    plan_id: number;
    plan_name: string;
    status: string;
    solve_seconds: number;
    scheduled_count: number;
    unscheduled_count: number;
  }>("/solver/one-click", payload);
  return data;
}

export interface SchedulePlanSummary {
  id: number;
  semester_id: number;
  org_node_id: number;
  plan_name: string;
  version_tag: string;
  run_mode: string;
  fitness_score: number;
  is_published: boolean;
}

export async function fetchSchedulePlans(semesterId?: number): Promise<SchedulePlanSummary[]> {
  const { data } = await apiClient.get<SchedulePlanSummary[]>("/workbench/plans", {
    params: semesterId ? { semester_id: semesterId } : undefined,
  });
  return data;
}

export async function publishSchedulePlan(planId: number) {
  const { data } = await apiClient.post(`/workbench/plans/${planId}/publish`);
  return data;
}

export async function toggleTaskLock(taskId: number, isLocked: boolean) {
  const { data } = await apiClient.patch(`/workbench/tasks/${taskId}/lock`, { is_locked: isLocked });
  return data;
}

export async function changeMyPassword(oldPassword: string, newPassword: string) {
  const { data } = await apiClient.post("/auth/change-password", {
    old_password: oldPassword,
    new_password: newPassword,
  });
  return data;
}

export interface FreeRoomItem {
  id: number;
  room_code: string;
  building: string;
  capacity: number;
  room_type: string;
  usage_mode: string;
  fixed_cohort_name?: string | null;
  sharing_policy: string;
}

export interface FreeRoomsResponse {
  week_no: number;
  day_of_week: number;
  period_index: number;
  total_rooms: number;
  occupied_count: number;
  free_count: number;
  free_rooms: FreeRoomItem[];
}

export interface PlanAnalyticsResponse {
  plan_id: number;
  plan_name: string;
  is_published: boolean;
  total_tasks: number;
  scheduled_sessions: number;
  completion_rate: number;
  avg_room_utilization: number;
  evening_sessions_count: number;
  combined_sessions_count: number;
  manual_adjusted_count: number;
  room_utilization: Array<{
    room_id: number;
    room_code: string;
    building: string;
    room_type: string;
    used_slots: number;
    utilization_pct: number;
  }>;
  master_matrix: Array<{
    cohort_id: number;
    cohort_name: string;
    student_count: number;
    slots: Record<string, string>;
  }>;
}

export async function executeSmartSwap(payload: {
  plan_id: number;
  detail_id_a: number;
  detail_id_b: number;
  scope: "SINGLE_DEPT" | "SCHOOL_WIDE";
}) {
  const { data } = await apiClient.post<{
    swapped: boolean;
    light: string;
    elapsed_ms: number;
    hard_conflicts: string[];
    soft_warnings: string[];
  }>("/validator/swap", payload);
  return data;
}

export async function queryFreeRooms(params: {
  week_no: number;
  day_of_week: number;
  period_index: number;
  room_type?: string;
  min_capacity?: number;
}): Promise<FreeRoomsResponse> {
  const { data } = await apiClient.get<FreeRoomsResponse>("/workbench/free-rooms", { params });
  return data;
}

export async function fetchPlanAnalytics(planId: number): Promise<PlanAnalyticsResponse> {
  const { data } = await apiClient.get<PlanAnalyticsResponse>(`/workbench/plans/${planId}/analytics`);
  return data;
}

export async function cloneSemesterTasks(sourceSemesterId: number, targetSemesterId: number) {
  const { data } = await apiClient.post<{ cloned_count: number; skipped_count: number }>(
    "/curriculum/tasks/clone-semester",
    { source_semester_id: sourceSemesterId, target_semester_id: targetSemesterId }
  );
  return data;
}

export interface OrgNodeManagerItem {
  id: number;
  org_node_id: number;
  user_id: number;
  username: string;
  real_name: string;
  title_name: string;
  permission_level: string;
}

export async function fetchOrgNodeManagers(nodeId: number): Promise<OrgNodeManagerItem[]> {
  const { data } = await apiClient.get<OrgNodeManagerItem[]>(`/org/nodes/${nodeId}/managers`);
  return data;
}

export async function bindOrgNodeManager(
  nodeId: number,
  payload: { user_id: number; title_name: string; permission_level: string }
): Promise<OrgNodeManagerItem> {
  const { data } = await apiClient.post<OrgNodeManagerItem>(`/org/nodes/${nodeId}/managers`, payload);
  return data;
}

export async function unbindOrgNodeManager(managerId: number) {
  await apiClient.delete(`/org/managers/${managerId}`);
}

export async function fetchMyPersonalOverview(): Promise<any> {
  const { data } = await apiClient.get("/auth/my-overview");
  return data;
}

export async function updateCourse(
  courseId: number,
  payload: Partial<{
    owner_org_id: number;
    course_code: string;
    course_name: string;
    course_category: string;
    required_room_type: string;
    default_weekly_sessions: number;
    default_total_hours: number;
    allow_combined: boolean;
  }>
): Promise<CourseItem> {
  const { data } = await apiClient.put<CourseItem>(`/curriculum/courses/${courseId}`, payload);
  return data;
}

export async function updateTeachingTask(
  taskId: number,
  payload: Partial<{
    teacher_id: number;
    cohort_ids: number[];
    required_room_type: string;
    weekly_sessions: number;
    total_hours: number;
    prefer_consecutive: boolean;
    start_week: number;
    end_week: number;
  }>
): Promise<TeachingTaskItem> {
  const { data } = await apiClient.put<TeachingTaskItem>(`/curriculum/tasks/${taskId}`, payload);
  return data;
}
