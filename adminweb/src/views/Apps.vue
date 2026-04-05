<template>
  <div>
    <div style="margin-bottom: 16px">
      <el-button type="primary" @click="openDialog()">
        <el-icon><Plus /></el-icon> 新增应用
      </el-button>
    </div>

    <el-table :data="apps" v-loading="loading" border stripe>
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="app_code" label="应用编码" width="160" />
      <el-table-column prop="app_name" label="应用名称" width="180" />
      <el-table-column prop="description" label="描述" min-width="200" />
      <el-table-column prop="payment_channel_name" label="支付渠道" width="160" />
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
          <el-popconfirm title="确定删除此应用？" @confirm="handleDelete(row.id)">
            <template #reference>
              <el-button type="danger" link>删除</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑应用' : '新增应用'" width="520px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <el-form-item label="应用编码" prop="app_code">
          <el-input v-model="form.app_code" :disabled="isEdit" placeholder="如: my_app" />
        </el-form-item>
        <el-form-item label="应用名称" prop="app_name">
          <el-input v-model="form.app_name" placeholder="请输入应用名称" />
        </el-form-item>
        <el-form-item label="描述" prop="description">
          <el-input v-model="form.description" type="textarea" :rows="3" placeholder="请输入描述" />
        </el-form-item>
        <el-form-item label="支付渠道" prop="payment_channel_id">
          <el-select v-model="form.payment_channel_id" placeholder="请选择支付渠道" style="width: 100%">
            <el-option v-for="ch in channels" :key="ch.id" :label="ch.channel_name" :value="ch.id" />
          </el-select>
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
const apps = ref<any[]>([])
const channels = ref<any[]>([])
const formRef = ref<FormInstance>()

const form = reactive({
  app_code: '',
  app_name: '',
  description: '',
  payment_channel_id: null as number | null,
  is_active: true,
})

const rules = {
  app_code: [{ required: true, message: '请输入应用编码', trigger: 'blur' }],
  app_name: [{ required: true, message: '请输入应用名称', trigger: 'blur' }],
  payment_channel_id: [{ required: true, message: '请选择支付渠道', trigger: 'change' }],
}

async function fetchApps() {
  loading.value = true
  try {
    const res = await request.get('/admin/apps')
    apps.value = res.data
  } finally {
    loading.value = false
  }
}

async function fetchChannels() {
  const res = await request.get('/admin/channels')
  channels.value = res.data
}

function openDialog(row?: any) {
  isEdit.value = !!row
  if (row) {
    editId.value = row.id
    Object.assign(form, {
      app_code: row.app_code,
      app_name: row.app_name,
      description: row.description || '',
      payment_channel_id: row.payment_channel_id,
      is_active: !!row.is_active,
    })
  } else {
    editId.value = 0
    Object.assign(form, { app_code: '', app_name: '', description: '', payment_channel_id: null, is_active: true })
  }
  dialogVisible.value = true
}

async function handleSave() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    if (isEdit.value) {
      await request.put(`/admin/apps/${editId.value}`, form)
      ElMessage.success('更新成功')
    } else {
      await request.post('/admin/apps', form)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    fetchApps()
  } finally {
    saving.value = false
  }
}

async function handleDelete(id: number) {
  await request.delete(`/admin/apps/${id}`)
  ElMessage.success('删除成功')
  fetchApps()
}

onMounted(() => {
  fetchApps()
  fetchChannels()
})
</script>
