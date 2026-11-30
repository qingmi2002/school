<template>
  <div class="split-layout">
    <el-card shadow="never" class="sub-nav">
      <div class="sub-title">组织架构二级导航</div>
      <div class="sub-tip">选校级看全部，选院/系/专业看对应级</div>
      <el-tree
        v-if="orgTree.length"
        :data="orgTree"
        node-key="id"
        default-expand-all
        highlight-current
        :expand-on-click-node="false"
        :props="{ label: 'node_name', children: 'children' }"
        @node-click="onSelectOrgNode"
      />
      <el-empty v-else description="暂无组织节点" :image-size="48" />
    </el-card>

    <el-card shadow="never" class="sub-main">
      <div class="scope-bar">
        <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
          <strong>{{ mode === "tasks" ? "本学期班级开课匹配" : "课程库管理" }}</strong>
          <el-tag type="primary" size="small">当前范围：{{ activeOrgName }}</el-tag>
          <span class="muted">点击课程名称即可查看详细信息并修改</span>
        </div>
        <div style="display: flex; gap: 8px">
          <el-button v-if="mode === 'tasks'" size="small" @click="cloneDialog = true">历史学期复用</el-button>
          <template v-if="mode === 'courses'">
            <el-button size="small" @click="downloadCourseTemplate">下载导入模板</el-button>
            <el-upload :show-file-list="false" accept=".xlsx" :http-request="handleImportCourses">
              <el-button size="small" type="warning">批量导入课程</el-button>
            </el-upload>
            <el-button size="small" @click="exportCoursesExcel">导出课程 Excel</el-button>
            <el-button size="small" type="primary" @click="openCreateCourse">+ 新增课程</el-button>
          </template>
          <el-button v-if="mode === 'tasks'" size="small" type="primary" @click="openCreateTask">+ 课程匹配班级开课</el-button>
        </div>
      </div>

      <!-- 视图 1：课程库管理 -->
      <template v-if="mode === 'courses'">
        <el-table :data="courses" size="small" border stripe>
          <el-table-column prop="course_code" label="课程代码" width="110" />
          <el-table-column label="课程名称（点击看详情/修改）" min-width="180">
            <template #default="{ row }">
              <el-button link type="primary" @click="openCourseDetail(row)">
                <strong>{{ row.course_name }}</strong>
              </el-button>
            </template>
          </el-table-column>
          <el-table-column prop="org_path_label" label="所属院 / 系 / 专业" min-width="200" />
          <el-table-column prop="course_category" label="类别" width="85" />
          <el-table-column label="教室类型" width="110">
            <template #default="{ row }">{{ roomTypeLabel(row.required_room_type) }}</template>
          </el-table-column>
          <el-table-column prop="default_total_hours" label="总学时" width="80" />
          <el-table-column prop="default_weekly_sessions" label="周节次" width="75" />
          <el-table-column label="合班" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="row.allow_combined ? 'success' : 'info'">
                {{ row.allow_combined ? "允许" : "单班" }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="120">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="openCourseDetail(row)">详情/改</el-button>
              <el-button link type="danger" size="small" @click="handleDeleteCourse(row.id)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </template>

      <!-- 视图 2：班级开课匹配（多选班级自动合班） -->
      <template v-else>
        <div class="bar-sub">
          <el-select v-model="filterCohortId" size="small" clearable placeholder="按上课班级筛选" style="width: 190px" @change="loadData">
            <el-option v-for="c in cohorts" :key="c.id" :label="`${c.cohort_name} (${c.student_count}人)`" :value="c.id" />
          </el-select>
          <span class="muted">在匹配班级时选 ≥2 个班即自动合班，无需单独合班操作</span>
        </div>

        <el-table :data="tasks" size="small" border stripe>
          <el-table-column label="课程名称" min-width="150">
            <template #default="{ row }">
              <el-button link type="primary" @click="openCourseById(row.course_id)">
                <strong>{{ row.course_name }}</strong>
              </el-button>
              <span class="muted"> ({{ row.course_code }})</span>
            </template>
          </el-table-column>
          <el-table-column prop="org_path_label" label="所属院 / 系 / 专业" min-width="180" />
          <el-table-column label="匹配班级（多选自动合班）" min-width="200">
            <template #default="{ row }">
              <el-tag :type="row.is_combined ? 'warning' : 'success'" size="small" style="margin-right: 6px">
                {{ row.is_combined ? "自动合班" : "单班" }}
              </el-tag>
              <span>{{ row.cohort_names.join(" + ") }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="total_students" label="人数" width="68" />
          <el-table-column prop="teacher_name" label="任课教师" width="95" />
          <el-table-column label="学期总课时与有效周" min-width="175">
            <template #default="{ row }">
              <el-tag size="small" :type="row.hours_sufficient === false ? 'danger' : 'success'" style="margin-right: 4px">
                {{ row.planned_actual_hours || 0 }}/{{ row.total_hours || "-" }}学时
              </el-tag>
              <span class="muted">{{ row.effective_weeks_label || `${row.start_week}-${row.end_week}周` }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="115">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="openEditTask(row)">调班/改</el-button>
              <el-button link type="danger" size="small" @click="handleDeleteTask(row.id)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </template>
    </el-card>

    <!-- 课程详细信息与修改弹窗 -->
    <el-dialog v-model="courseDialog" :title="editingCourseId ? '课程详细信息与修改' : '新增课程'" width="500px">
      <el-form :model="courseForm" label-width="104px" size="small">
        <el-form-item label="归属组织节点">
          <el-tree-select
            v-model="courseForm.owner_org_id"
            :data="orgTree"
            node-key="id"
            :props="{ label: 'node_name', value: 'id', children: 'children' }"
            check-strictly
            style="width: 100%"
            placeholder="选择归属院 / 系 / 专业"
          />
        </el-form-item>
        <el-form-item label="课程代码"><el-input v-model="courseForm.course_code" placeholder="如 CS201" /></el-form-item>
        <el-form-item label="课程名称"><el-input v-model="courseForm.course_name" placeholder="如 数据结构" /></el-form-item>
        <el-form-item label="课程类别">
          <el-select v-model="courseForm.course_category" style="width: 100%">
            <el-option label="理论课 (THEORY)" value="THEORY" />
            <el-option label="实验/上机 (LAB)" value="LAB" />
            <el-option label="理实一体 (MIXED)" value="MIXED" />
          </el-select>
        </el-form-item>
        <el-form-item label="默认教室类型">
          <el-select v-model="courseForm.required_room_type" style="width: 100%">
            <el-option label="普通教室" value="NORMAL" />
            <el-option label="阶梯/合班大教室" value="LECTURE_HALL" />
            <el-option label="计算机机房" value="COMPUTER_LAB" />
            <el-option label="专业实验室" value="NETWORK_LAB" />
            <el-option label="实训室" value="TRAINING_ROOM" />
          </el-select>
        </el-form-item>
        <el-form-item label="默认总学时"><el-input-number v-model="courseForm.default_total_hours" :min="4" :max="200" :step="2" /></el-form-item>
        <el-form-item label="默认周节次"><el-input-number v-model="courseForm.default_weekly_sessions" :min="1" :max="6" /></el-form-item>
        <el-form-item label="允许合班"><el-switch v-model="courseForm.allow_combined" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="courseDialog = false">取消</el-button>
        <el-button size="small" type="primary" @click="handleSaveCourse">保存修改</el-button>
      </template>
    </el-dialog>

    <!-- 课程匹配班级开课（多选自动合班）弹窗 -->
    <el-dialog v-model="taskDialog" :title="editingTaskId ? '修改开课班级与参数' : '课程匹配班级开课（多选自动合班）'" width="540px">
      <el-form :model="taskForm" label-width="96px" size="small">
        <el-form-item v-if="!editingTaskId" label="选择课程">
          <el-select v-model="taskForm.course_id" style="width: 100%" placeholder="选择当前范围课程" @change="onCoursePicked">
            <el-option v-for="c in courses" :key="c.id" :label="`${c.course_name} (${c.course_code}) · ${c.org_path_label || ''}`" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="匹配上课班级">
          <el-select v-model="taskForm.cohort_ids" multiple style="width: 100%" placeholder="选 1 个班=单班；选 ≥2 个班=自动合班">
            <el-option v-for="c in cohorts" :key="c.id" :label="`${c.cohort_name} (${c.student_count}人)`" :value="c.id" />
          </el-select>
          <div v-if="taskForm.cohort_ids.length >= 2" style="margin-top: 6px">
            <el-tag type="warning" size="small">已自动识别为合班课（共 {{ selectedStudentsCount }} 人，排课自动走大容量流动教室）</el-tag>
          </div>
        </el-form-item>
        <el-form-item label="任课教师">
          <el-select v-model="taskForm.teacher_id" style="width: 100%" placeholder="选择任课教师">
            <el-option v-for="t in teachers" :key="t.id" :label="`${t.real_name} (${t.username})`" :value="t.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="教室类型">
          <el-select v-model="taskForm.required_room_type" style="width: 100%" clearable placeholder="默认跟随课程库">
            <el-option label="普通教室" value="NORMAL" />
            <el-option label="阶梯/合班大教室" value="LECTURE_HALL" />
            <el-option label="计算机机房" value="COMPUTER_LAB" />
            <el-option label="专业实验室" value="NETWORK_LAB" />
            <el-option label="实训室" value="TRAINING_ROOM" />
          </el-select>
        </el-form-item>
        <el-form-item label="总学时与周次">
          <el-input-number v-model="taskForm.total_hours" :min="4" :max="200" :step="2" style="width: 105px" />
          <span style="margin: 0 6px">学时 · 周</span>
          <el-input-number v-model="taskForm.weekly_sessions" :min="1" :max="6" style="width: 85px" />
          <span style="margin: 0 6px">次</span>
        </el-form-item>
        <el-form-item label="起止周与连堂">
          <el-input-number v-model="taskForm.start_week" :min="1" :max="24" style="width: 88px" />
          <span style="margin: 0 6px">至</span>
          <el-input-number v-model="taskForm.end_week" :min="1" :max="24" style="width: 88px" />
          <span style="margin: 0 10px 0 6px">周</span>
          <el-checkbox v-model="taskForm.prefer_consecutive">实验/上机连堂</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="taskDialog = false">取消</el-button>
        <el-button size="small" type="primary" @click="handleSaveTask">保存</el-button>
      </template>
    </el-dialog>

    <!-- 历史学期一键复用弹窗 -->
    <el-dialog v-model="cloneDialog" title="从历史学期一键复用开课任务" width="420px">
      <el-form label-width="90px" size="small">
        <el-form-item label="源学期">
          <el-select v-model="cloneForm.sourceId" style="width: 100%">
            <el-option v-for="s in semesters" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标学期">
          <el-select v-model="cloneForm.targetId" style="width: 100%">
            <el-option v-for="s in semesters" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="cloneDialog = false">取消</el-button>
        <el-button size="small" type="primary" @click="handleCloneSemester">开始复用</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import {
  apiClient,
  cloneSemesterTasks,
  createCourse,
  createTeachingTask,
  deleteCourse,
  deleteTeachingTask,
  fetchCourses,
  fetchOrgTree,
  fetchTeachingTasks,
  updateCourse,
  updateTeachingTask,
  type CourseItem,
  type OrgNodeTreeItem,
  type TeachingTaskItem,
} from "../api/client";

withDefaults(defineProps<{ mode?: "courses" | "tasks" }>(), { mode: "courses" });

const orgTree = ref<OrgNodeTreeItem[]>([]);
const selectedOrgId = ref<number | undefined>(undefined);
const activeOrgName = ref("全校（全部）");

const courses = ref<CourseItem[]>([]);
const tasks = ref<TeachingTaskItem[]>([]);
const cohorts = ref<Array<{ id: number; cohort_name: string; student_count: number }>>([]);
const teachers = ref<Array<{ id: number; real_name: string; username: string }>>([]);
const semesters = ref<Array<{ id: number; name: string }>>([]);
const filterCohortId = ref<number | undefined>(undefined);

const courseDialog = ref(false);
const editingCourseId = ref<number | null>(null);
const courseForm = reactive({
  owner_org_id: undefined as number | undefined,
  course_code: "",
  course_name: "",
  course_category: "THEORY",
  required_room_type: "NORMAL",
  default_weekly_sessions: 2,
  default_total_hours: 32,
  allow_combined: true,
});

const taskDialog = ref(false);
const editingTaskId = ref<number | null>(null);
const taskForm = reactive({
  course_id: undefined as number | undefined,
  cohort_ids: [] as number[],
  teacher_id: undefined as number | undefined,
  required_room_type: "",
  weekly_sessions: 2,
  total_hours: 32,
  prefer_consecutive: false,
  start_week: 1,
  end_week: 18,
});

const cloneDialog = ref(false);
const cloneForm = reactive({ sourceId: undefined as number | undefined, targetId: undefined as number | undefined });

const selectedStudentsCount = computed(() =>
  cohorts.value.filter((c) => taskForm.cohort_ids.includes(c.id)).reduce((s, c) => s + (c.student_count || 0), 0)
);

function roomTypeLabel(t?: string | null) {
  const m: Record<string, string> = {
    NORMAL: "普通教室",
    COMPUTER_LAB: "计算机机房",
    NETWORK_LAB: "专业实验室",
    TRAINING_ROOM: "实训室",
    LECTURE_HALL: "阶梯大教室",
  };
  return t ? m[t] || t : "自动适配";
}

async function onSelectOrgNode(node: OrgNodeTreeItem) {
  selectedOrgId.value = node.id;
  activeOrgName.value = node.node_name;
  await loadData();
}

async function loadData() {
  const [cRes, tRes] = await Promise.allSettled([
    fetchCourses(selectedOrgId.value),
    fetchTeachingTasks({
      org_node_id: selectedOrgId.value,
      cohort_id: filterCohortId.value,
    }),
  ]);
  if (cRes.status === "fulfilled") courses.value = cRes.value;
  if (tRes.status === "fulfilled") tasks.value = tRes.value;
}

async function loadBase() {
  const [treeRes, cohortRes, teacherRes, semRes] = await Promise.allSettled([
    fetchOrgTree(),
    apiClient.get("/resources/cohorts"),
    apiClient.get("/resources/teachers"),
    apiClient.get("/resources/semesters"),
  ]);
  if (treeRes.status === "fulfilled") {
    orgTree.value = treeRes.value || [];
    if (orgTree.value[0]) {
      selectedOrgId.value = orgTree.value[0].id;
      activeOrgName.value = `${orgTree.value[0].node_name}（全部）`;
    }
  }
  if (cohortRes.status === "fulfilled") cohorts.value = cohortRes.value.data || [];
  if (teacherRes.status === "fulfilled") teachers.value = teacherRes.value.data || [];
  if (semRes.status === "fulfilled") semesters.value = semRes.value.data || [];
  await loadData();
}

async function _downloadAuthBlob(url: string, filename: string) {
  const { data } = await apiClient.get(url, { responseType: "blob" });
  const blobUrl = URL.createObjectURL(data);
  const a = document.createElement("a");
  a.href = blobUrl;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(blobUrl);
}

async function downloadCourseTemplate() {
  await _downloadAuthBlob("/curriculum/courses/template", "课程库批量导入模板.xlsx");
}

async function exportCoursesExcel() {
  const q = selectedOrgId.value ? `?owner_org_id=${selectedOrgId.value}` : "";
  await _downloadAuthBlob(`/curriculum/courses/export${q}`, "课程库导出.xlsx");
}

async function handleImportCourses(opt: any) {
  const fd = new FormData();
  fd.append("file", opt.file);
  try {
    const q = selectedOrgId.value ? `?default_org_id=${selectedOrgId.value}` : "";
    const { data } = await apiClient.post(`/curriculum/courses/import${q}`, fd);
    ElMessage.success(`课程导入完成：新增 ${data.created_count} 门，更新 ${data.updated_count} 门${data.error_count ? `，跳过 ${data.error_count} 行` : ""}`);
    await loadData();
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "导入失败，请使用标准 .xlsx 模板");
  }
}

function openCreateCourse() {
  editingCourseId.value = null;
  courseForm.owner_org_id = selectedOrgId.value || orgTree.value[0]?.id;
  courseForm.course_code = "";
  courseForm.course_name = "";
  courseForm.course_category = "THEORY";
  courseForm.required_room_type = "NORMAL";
  courseForm.default_weekly_sessions = 2;
  courseForm.default_total_hours = 32;
  courseForm.allow_combined = true;
  courseDialog.value = true;
}

function openCourseDetail(row: CourseItem) {
  editingCourseId.value = row.id;
  courseForm.owner_org_id = row.owner_org_id;
  courseForm.course_code = row.course_code;
  courseForm.course_name = row.course_name;
  courseForm.course_category = row.course_category;
  courseForm.required_room_type = row.required_room_type;
  courseForm.default_weekly_sessions = row.default_weekly_sessions;
  courseForm.default_total_hours = row.default_total_hours || 32;
  courseForm.allow_combined = row.allow_combined;
  courseDialog.value = true;
}

function openCourseById(courseId?: number | null) {
  if (!courseId) return;
  const found = courses.value.find((c) => c.id === courseId);
  if (found) openCourseDetail(found);
}

async function handleSaveCourse() {
  if (!courseForm.course_code || !courseForm.course_name) {
    ElMessage.warning("请填写课程代码和名称");
    return;
  }
  if (editingCourseId.value) {
    await updateCourse(editingCourseId.value, { ...courseForm });
    ElMessage.success("课程信息已更新");
  } else {
    await createCourse({ ...courseForm });
    ElMessage.success("课程已创建");
  }
  courseDialog.value = false;
  await loadData();
}

async function handleDeleteCourse(id: number) {
  await deleteCourse(id);
  ElMessage.success("课程已删除");
  await loadData();
}

function openCreateTask() {
  editingTaskId.value = null;
  taskForm.course_id = courses.value[0]?.id;
  taskForm.cohort_ids = [];
  taskForm.teacher_id = teachers.value[0]?.id;
  taskForm.required_room_type = "";
  taskForm.weekly_sessions = 2;
  taskForm.total_hours = 32;
  taskForm.prefer_consecutive = false;
  taskForm.start_week = 1;
  taskForm.end_week = 18;
  onCoursePicked(taskForm.course_id);
  taskDialog.value = true;
}

function onCoursePicked(cid?: number) {
  const c = courses.value.find((x) => x.id === cid);
  if (!c) return;
  taskForm.required_room_type = c.required_room_type;
  taskForm.weekly_sessions = c.default_weekly_sessions;
  taskForm.total_hours = c.default_total_hours || 32;
}

function openEditTask(row: TeachingTaskItem) {
  editingTaskId.value = row.id;
  taskForm.course_id = row.course_id || undefined;
  taskForm.cohort_ids = [...row.cohort_ids];
  taskForm.teacher_id = row.teacher_id;
  taskForm.required_room_type = row.required_room_type || "";
  taskForm.weekly_sessions = row.weekly_sessions;
  taskForm.total_hours = row.total_hours || 32;
  taskForm.prefer_consecutive = Boolean(row.prefer_consecutive);
  taskForm.start_week = row.start_week;
  taskForm.end_week = row.end_week;
  taskDialog.value = true;
}

async function handleSaveTask() {
  if (!taskForm.teacher_id || taskForm.cohort_ids.length === 0) {
    ElMessage.warning("请选择任课教师和至少一个上课班级");
    return;
  }
  try {
    if (editingTaskId.value) {
      await updateTeachingTask(editingTaskId.value, {
        teacher_id: taskForm.teacher_id,
        cohort_ids: taskForm.cohort_ids,
        required_room_type: taskForm.required_room_type || undefined,
        weekly_sessions: taskForm.weekly_sessions,
        total_hours: taskForm.total_hours,
        prefer_consecutive: taskForm.prefer_consecutive,
        start_week: taskForm.start_week,
        end_week: taskForm.end_week,
      });
      ElMessage.success("开课任务已更新");
    } else {
      if (!taskForm.course_id) {
        ElMessage.warning("请先选择课程");
        return;
      }
      await createTeachingTask({
        course_id: taskForm.course_id,
        teacher_id: taskForm.teacher_id,
        cohort_ids: taskForm.cohort_ids,
        required_room_type: taskForm.required_room_type || undefined,
        weekly_sessions: taskForm.weekly_sessions,
        total_hours: taskForm.total_hours,
        prefer_consecutive: taskForm.prefer_consecutive,
        start_week: taskForm.start_week,
        end_week: taskForm.end_week,
      });
      ElMessage.success(taskForm.cohort_ids.length >= 2 ? "已自动创建合班开课任务" : "已创建单班开课任务");
    }
    taskDialog.value = false;
    await loadData();
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "保存失败");
  }
}

async function handleDeleteTask(id: number) {
  await deleteTeachingTask(id);
  ElMessage.success("已删除任务");
  await loadData();
}

async function handleCloneSemester() {
  if (!cloneForm.sourceId || !cloneForm.targetId) {
    ElMessage.warning("请选择源学期和目标学期");
    return;
  }
  const r = await cloneSemesterTasks(cloneForm.sourceId, cloneForm.targetId);
  ElMessage.success(`复用完成：新增 ${r.cloned_count} 条，跳过重复 ${r.skipped_count} 条`);
  cloneDialog.value = false;
  await loadData();
}

onMounted(loadBase);
</script>

<style scoped>
.split-layout { display: flex; gap: 12px; align-items: flex-start; }
.sub-nav { width: 230px; flex-shrink: 0; }
.sub-main { flex: 1; min-width: 0; }
.sub-title { font-weight: 600; font-size: 13px; margin-bottom: 4px; }
.sub-tip { font-size: 11px; color: #64748b; margin-bottom: 10px; }
.scope-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; flex-wrap: wrap; gap: 8px; }
.bar-sub { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.muted { color: #64748b; font-size: 12px; }
</style>
