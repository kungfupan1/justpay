<template>
  <div>
    <div style="margin-bottom: 16px; display: flex; gap: 12px; align-items: center">
      <el-select v-model="filterAppId" placeholder="筛选应用" clearable style="width: 220px" @change="fetchPlans">
        <el-option v-for="app in apps" :key="app.id" :label="app.app_name" :value="app.id" />
      </el-select>
      <el-button type="primary" @click="openDialog()">
        <el-icon><Plus /></el-icon> 新增套餐
      </el-button>
    </div>

    <el-table :data="plans" v-loading="loading" border stripe>
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="app_name" label="所属应用" width="160" />
      <el-table-column prop="plan_code" label="套餐编码" width="160" />
      <el-table-column prop="plan_name" label="套餐名称" width="180" />
      <el-table-column prop="price" label="价格(元)" width="120" align="right">
        <template #default="{ row }">
          {{ Number(row.price).toFixed(2) }}
        </template>
      </el-table-column>
      <el-table-column prop="duration_days" label="天数" width="100" align="center" />
      <el-table-column prop="sort_order" label="排序" width="80" align="center" />
      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'">
            {{ row.is_active ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="160" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link @click="openDialog(row)">编辑</el-button>
          <el-popconfirm title="确定删除此套餐？" @confirm="handleDelete(row.id)">
            <template #reference>
              <el-button type="danger" link>删除</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑套餐' : '新增套餐'" width="520px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <el-form-item label="所属应用" prop="app_id">
          <el-select v-model="form.app_id" placeholder="请选择应用" style="width: 100%">
            <el-option v-for="app in apps" :key="app.id" :label="app.app_name" :value="app.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="套餐编码" prop="plan_code">
          <el-input v-model="form.plan_code" :disabled="isEdit" placeholder="如: monthly" />
        </el-form-item>
        <el-form-item label="套餐名称" prop="plan_name">
          <el-input v-model="form.plan_name" placeholder="请输入套餐名称" />
        </el-form-item>
        <el-form-item label="价格(元)" prop="price">
          <el-input-number v-model="form.price" :min="0" :precision="2" style="width: 100%" />
        </el-form-item>
        <el-form-item label="有效天数" prop="duration_days">
          <el-input-number v-model="form.duration_days" :min="1" style="width: 100%" />
        </el-form-item>
        <el-form-item label="排序" prop="sort_order">
          <el-input-number v-model="form.sort_order" :min="0" style="width: 100%" />
        </el-form-item>
        <el-form-item label="是否启用">
          <el-switch v-model="form.is_active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import type { FormInstance } from 'element-plus'
import request from '../utils/request'

const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const isEdit = ref(false)
const editId = ref(0)
const plans = ref<any[]>([])
const apps = ref<any[]>([])
const filterAppId = ref<number | ''>('')
const formRef = ref<FormInstance>()

const form = reactive({
  app_id: null as number | null,
  plan_code: '',
  plan_name: '',
  price: 0,
  duration_days: 30,
  sort_order: 0,
  is_active: true,
})

const rules = {
  app_id: [{ required: true, message: '请选择应用', trigger: 'change' }],
  plan_code: [{ required: true, message: '请输入套餐编码', trigger: 'blur' }],
  plan_name: [{ required: true, message: '请输入套餐名称', trigger: 'blur' }],
  price: [{ required: true, message: '请输入价格', trigger: 'blur' }],
  duration_days: [{ required: true, message: '请输入有效天数', trigger: 'blur' }],
}

async function fetchApps() {
  const res = await request.get('/admin/apps')
  apps.value = res.data
}

async function fetchPlans() {
  loading.value = true
  try {
    const params: any = {}
    if (filterAppId.value) params.app_id = filterAppId.value
    const res = await request.get('/admin/plans', { params })
    plans.value = res.data
  } finally {
    loading.value = false
  }
}

function openDialog(row?: any) {
  isEdit.value = !!row
  if (row) {
    editId.value = row.id
    Object.assign(form, {
      app_id: row.app_id,
      plan_code: row.plan_code,
      plan_name: row.plan_name,
      price: Number(row.price),
      duration_days: row.duration_days,
      sort_order: row.sort_order,
      is_active: !!row.is_active,
    })
  } else {
    editId.value = 0
    Object.assign(form, { app_id: null, plan_code: '', plan_name: '', price: 0, duration_days: 30, sort_order: 0, is_active: true })
  }
  dialogVisible.value = true
}

async function handleSave() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    if (isEdit.value) {
      await request.put(`/admin/plans/${editId.value}`, form)
      ElMessage.success('更新成功')
    } else {
      await request.post('/admin/plans', form)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    fetchPlans()
  } finally {
    saving.value = false
  }
}

async function handleDelete(id: number) {
  await request.delete(`/admin/plans/${id}`)
  ElMessage.success('删除成功')
  fetchPlans()
}

onMounted(() => {
  fetchApps()
  fetchPlans()
})
</script>
