<template>
  <div>
    <div style="margin-bottom: 16px">
      <el-button type="primary" @click="fetchConfigs">
        <el-icon><Refresh /></el-icon> 刷新
      </el-button>
    </div>

    <el-table :data="configs" v-loading="loading" border stripe>
      <el-table-column prop="config_key" label="配置键" width="200" />
      <el-table-column label="配置值" min-width="300">
        <template #default="{ row }">
          <span v-if="row.is_secret" style="color: #909399">{{ row.config_value }}</span>
          <span v-else>{{ row.config_value }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="description" label="描述" min-width="200" />
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link @click="openDialog(row)">编辑</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" title="编辑配置" width="500px" destroy-on-close>
      <el-form label-width="100px">
        <el-form-item label="配置键">
          <el-input :model-value="editForm.config_key" disabled />
        </el-form-item>
        <el-form-item label="描述">
          <el-input :model-value="editForm.description" disabled />
        </el-form-item>
        <el-form-item label="配置值">
          <el-input
            v-model="editForm.config_value"
            type="textarea"
            :rows="4"
            :placeholder="editForm.is_secret ? '输入新值（当前为掩码）' : '请输入配置值'"
          />
          <div v-if="editForm.is_secret" style="color: #e6a23c; font-size: 12px; margin-top: 4px">
            此为敏感配置，当前显示值为掩码，修改时请输入完整的新值
          </div>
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
import request from '../utils/request'

const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const configs = ref<any[]>([])

const editForm = reactive({
  config_key: '',
  config_value: '',
  description: '',
  is_secret: false,
})

async function fetchConfigs() {
  loading.value = true
  try {
    const res = await request.get('/admin/config')
    configs.value = res.data
  } finally {
    loading.value = false
  }
}

function openDialog(row: any) {
  Object.assign(editForm, {
    config_key: row.config_key,
    config_value: row.config_value,
    description: row.description || '',
    is_secret: row.is_secret || false,
  })
  dialogVisible.value = true
}

async function handleSave() {
  saving.value = true
  try {
    await request.put('/admin/config', {
      config_key: editForm.config_key,
      config_value: editForm.config_value,
    })
    ElMessage.success('更新成功')
    dialogVisible.value = false
    fetchConfigs()
  } finally {
    saving.value = false
  }
}

onMounted(fetchConfigs)
</script>
