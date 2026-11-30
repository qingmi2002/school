<template>
  <div class="split-layout">
    <el-card shadow="never" class="sub-nav">
      <div class="sub-title">组织架构二级导航</div>
      <div class="sub-tip">选校看全校，选院/系/专业看下级教师</div>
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
      <div class="top-bar">
        <div class="filters">
          <el-tag type="primary" size="small">{{ activeOrgName }}</el-tag>
          <el-input v-model="keyword" size="small" clearable placeholder="搜工号 / 姓名" style="width: 155px" />
          <el-select v-model="roleFilter" size="small" clearable placeholder="全部权限" style="width: 120px">
            <el-option label="普通教师" value="TEACHER" />
            <el-option label="教研室主任" value="TEACHING_LEAD" />
          </el-select>
          <el-switch
            v-model="windowOpen"
            size="small"
            active-text="开放教师填报禁排"
            inactive-text="已关填报"
            @change="handleToggleWindow"
          />
        </div>
        <div class="actions">
          <el-button size="small" @click="downloadDomainExcel('teachers')">导出教师</el-button>
          <el-button size="small" @click="downloadMasterTemplate">下载模板</el-button>
          <el-upload :show-file-list="false" accept=".xlsx" :http-request="handleImport">
            <el-button size="small" type="warning">批量导入</el-button>
          </el-upload>
          <el-button size="small" type="primary" @click="openCreate">+ 新增教师</el-button>
        </div>
      </div>

      <el-table :data="filteredTeachers" size="small" border stripe>
        <el-table-column prop="username" label="工号" width="105" />
        <el-table-column label="姓名（点姓名看负荷）" min-width="115">
          <template #default="{ row }">
            <el-button link type="primary" @click="openWorkloadDrawer(row)">
              <strong>{{ row.real_name }}</strong>
            </el-button>
          </template>
        </el-table-column>
        <el-table-column prop="org_path_label" label="所属院 / 系 / 专业" min-width="175" />
        <el-table-column label="权限级别" width="105">
          <template #default="{ row }">
            <el-tag size="small" :type="row.role_code === 'TEACHING_LEAD' ? 'warning' : 'info'">
              {{ row.role_code === "TEACHING_LEAD" ? "教研室主任" : "普通教师" }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="优先级" width="75">
          <template #default="{ row }">L{{ row.teacher_priority || 1 }}</template>
        </el-table-column>
        <el-table-column label="多课多班负荷" min-width="165">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openWorkloadDrawer(row)">
              {{ row.task_count || 0 }}门 · 周{{ row.total_weekly_sessions || 0 }}节 · {{ row.total_semester_hours || 0 }}学时
            </el-button>
          </template>
        </el-table-column>
        <el-table-column label="禁排时段" width="95">
          <template #default="{ row }">
            <el-button link :type="(row.unavail_count || 0) > 0 ? 'danger' : 'info'" size="small" @click="openUnavailModal(row)">
              {{ row.unavail_count || 0 }} 个时段
            </el-button>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="215" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openWorkloadDrawer(row)">负荷详情</el-button>
            <el-button link type="warning" size="small" @click="openUnavailModal(row)">禁排</el-button>
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="handleDelete(row.id)">停用</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 1. 新增 / 编辑教师弹窗（含重置密码） -->
    <el-dialog v-model="editDialog" :title="editingId ? '编辑教师档案与权限' : '新增教师'" width="450px">
      <el-form :model="form" label-width="96px" size="small">
        <el-form-item label="工号"><el-input v-model="form.username" :disabled="Boolean(editingId)" /></el-form-item>
        <el-form-item label="姓名"><el-input v-model="form.real_name" /></el-form-item>
        <el-form-item label="所属院/系/专业">
          <el-tree-select
            v-model="form.org_node_id"
            :data="orgTree"
            node-key="id"
            :props="{ label: 'node_name', value: 'id', children: 'children' }"
            check-strictly
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="权限级别">
          <el-select v-model="form.role_code" style="width: 100%">
            <el-option label="普通教师 (TEACHER)" value="TEACHER" />
            <el-option label="教研室主任 / 课程组长 (TEACHING_LEAD)" value="TEACHING_LEAD" />
          </el-select>
        </el-form-item>
        <el-form-item label="排课优先级">
          <el-select v-model="form.teacher_priority" style="width: 100%">
            <el-option label="1 - 普通教师" :value="1" />
            <el-option label="2 - 骨干 / 教授" :value="2" />
            <el-option label="3 - 外聘 / 特聘高优" :value="3" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="editingId" label="账号安全">
          <el-button size="small" type="danger" plain @click="handleResetPwd">重置密码为 123456</el-button>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="editDialog = false">取消</el-button>
        <el-button size="small" type="primary" @click="handleSaveTeacher">保存</el-button>
      </template>
    </el-dialog>

    <!-- 2. 按教师直达禁排网格弹窗（无需二次选教师） -->
    <el-dialog v-model="unavailDialog" :title="`禁排设置 — ${activeTeacher?.real_name || ''}`" width="660px" destroy-on-close>
      <TeacherUnavailableGrid v-if="activeTeacher" :teacher-id="activeTeacher.id" @saved="onUnavailSaved" />
    </el-dialog>

    <!-- 3. 教师多课多班教学负荷详情抽屉 -->
    <el-drawer v-model="workloadDrawer" :title="`教学负荷明细 — ${activeTeacher?.real_name || ''}`" size="640px">
      <div v-if="activeTeacher" style="display: flex; flex-direction: column; gap: 12px">
        <el-descriptions :column="2" size="small" border>
          <el-descriptions-item label="工号">{{ activeTeacher.username }}</el-descriptions-item>
          <el-descriptions-item label="所属部门">{{ activeTeacher.org_path_label }}</el-descriptions-item>
          <el-descriptions-item label="权限级别">{{ activeTeacher.role_code === "TEACHING_LEAD" ? "教研室主任" : "普通教师" }}</el-descriptions-item>
          <el-descriptions-item label="总负荷">{{ activeTeacher.task_count || 0 }} 门 · 周 {{ activeTeacher.total_weekly_sessions || 0 }} 节 · {{ activeTeacher.total_semester_hours || 0 }} 学时</el-descriptions-item>
        </el-descriptions>

        <el-table :data="teacherTasks" size="small" border stripe>
          <el-table-column prop="course_name" label="课程名称" min-width="130" />
          <el-table-column label="上课班级" min-width="150">
            <template #default="{ row }">
              <el-tag size="small" :type="row.is_combined ? 'warning' : 'success'" style="margin-right: 4px">
                {{ row.is_combined ? "合班" : "单班" }}
              </el-tag>
              {{ row.cohort_names.join(" + ") }}
            </template>
          </el-table-column>
          <el-table-column prop="total_students" label="人数" width="60" />
          <el-table-column prop="weekly_sessions" label="周节" width="60" />
          <el-table-column label="总学时 / 有效周" min-width="145">
            <template #default="{ row }">{{ row.planned_actual_hours || 0 }}学时 · {{ row.effective_weeks_label }}</template>
          </el-table-column>
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import {
  apiClient,
  fetchOrgTree,
  fetchTeacherUnavailWindow,
  fetchTeachingTasks,
  setTeacherUnavailWindow,
  type OrgNodeTreeItem,
  type TeachingTaskItem,
} from "../api/client";
import {
  addTeacher,
  deleteTeacher,
  downloadDomainExcel,
  getTeachers,
  updateTeacher,
  type TeacherItem,
} from "../api/resources";
import TeacherUnavailableGrid from "./TeacherUnavailableGrid.vue";

const orgTree = ref<OrgNodeTreeItem[]>([]);
const selectedOrgId = ref<number | undefined>(undefined);
const activeOrgName = ref("全校");
const keyword = ref("");
const roleFilter = ref("");
const windowOpen = ref(true);

const teachers = ref<TeacherItem[]>([]);
const editDialog = ref(false);
const editingId = ref<number | null>(null);
const form = reactive({
  username: "",
  real_name: "",
  org_node_id: 1,
  role_code: "TEACHER",
  teacher_priority: 1,
});

const unavailDialog = ref(false);
const workloadDrawer = ref(false);
const activeTeacher = ref<TeacherItem | null>(null);
const teacherTasks = ref<TeachingTaskItem[]>([]);

const filteredTeachers = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  return teachers.value.filter((t) => {
    if (roleFilter.value && t.role_code !== roleFilter.value) return false;
    if (kw && !t.real_name.toLowerCase().includes(kw) && !t.username.toLowerCase().includes(kw)) return false;
    return true;
  });
});

async function onSelectOrgNode(node: OrgNodeTreeItem) {
  selectedOrgId.value = node.id;
  activeOrgName.value = node.node_name;
  await loadTeachers();
}

async function loadTeachers() {
  teachers.value = await getTeachers(selectedOrgId.value);
}

async function loadAll() {
  const [treeRes, winRes] = await Promise.allSettled([fetchOrgTree(), fetchTeacherUnavailWindow()]);
  if (treeRes.status === "fulfilled") {
    orgTree.value = treeRes.value || [];
    if (orgTree.value[0]) {
      selectedOrgId.value = orgTree.value[0].id;
      activeOrgName.value = `${orgTree.value[0].node_name}（全部）`;
    }
  }
  if (winRes.status === "fulfilled") windowOpen.value = winRes.value.is_open;
  await loadTeachers();
}

async function handleToggleWindow(val: string | number | boolean) {
  await setTeacherUnavailWindow(Boolean(val));
  ElMessage.success(Boolean(val) ? "已开放教师自助禁排填报" : "已关闭教师自助禁排填报");
}

function downloadMasterTemplate() {
  window.open("/api/v1/resources/master-import/template", "_blank");
}

async function handleImport(opt: any) {
  const fd = new FormData();
  fd.append("file", opt.file);
  await apiClient.post("/resources/master-import/upload", fd);
  ElMessage.success("导入完成");
  await loadTeachers();
}

function openCreate() {
  editingId.value = null;
  form.username = "";
  form.real_name = "";
  form.org_node_id = selectedOrgId.value || orgTree.value[0]?.id || 1;
  form.role_code = "TEACHER";
  form.teacher_priority = 1;
  editDialog.value = true;
}

function openEdit(row: TeacherItem) {
  editingId.value = row.id;
  form.username = row.username;
  form.real_name = row.real_name;
  form.org_node_id = row.org_node_id;
  form.role_code = row.role_code || "TEACHER";
  form.teacher_priority = row.teacher_priority || 1;
  editDialog.value = true;
}

async function handleSaveTeacher() {
  if (!form.username || !form.real_name) {
    ElMessage.warning("请填写工号和姓名");
    return;
  }
  if (editingId.value) {
    await updateTeacher(editingId.value, {
      real_name: form.real_name,
      org_node_id: form.org_node_id,
      role_code: form.role_code,
      teacher_priority: form.teacher_priority,
    });
    ElMessage.success("教师信息已更新");
  } else {
    await addTeacher({
      username: form.username,
      real_name: form.real_name,
      org_node_id: form.org_node_id,
      role_code: form.role_code,
      teacher_priority: form.teacher_priority,
    });
    ElMessage.success("教师已添加");
  }
  editDialog.value = false;
  await loadTeachers();
}

async function handleResetPwd() {
  if (!editingId.value) return;
  await apiClient.post("/auth/reset-password", { user_id: editingId.value, new_password: "123456" });
  ElMessage.success("密码已重置为 123456");
}

async function handleDelete(id: number) {
  await deleteTeacher(id);
  ElMessage.success("已停用");
  await loadTeachers();
}

function openUnavailModal(row: TeacherItem) {
  activeTeacher.value = row;
  unavailDialog.value = true;
}

async function onUnavailSaved() {
  unavailDialog.value = false;
  await loadTeachers();
}

async function openWorkloadDrawer(row: TeacherItem) {
  activeTeacher.value = row;
  teacherTasks.value = await fetchTeachingTasks({ teacher_id: row.id });
  workloadDrawer.value = true;
}

onMounted(loadAll);
</script>

<style scoped>
.split-layout { display: flex; gap: 12px; align-items: flex-start; }
.sub-nav { width: 225px; flex-shrink: 0; }
.sub-main { flex: 1; min-width: 0; }
.sub-title { font-weight: 600; font-size: 13px; margin-bottom: 4px; }
.sub-tip { font-size: 11px; color: #64748b; margin-bottom: 10px; }
.top-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; gap: 8px; flex-wrap: wrap; }
.filters { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
</style>
