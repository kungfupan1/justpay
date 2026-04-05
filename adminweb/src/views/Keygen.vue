<template>
  <div>
    <el-row :gutter="20">
      <!-- 左侧：生成表单 -->
      <el-col :span="14">
        <el-card shadow="hover">
          <template #header>
            <span style="font-size: 16px; font-weight: 600">授权码生成器</span>
          </template>

          <el-alert type="info" :closable="false" style="margin-bottom: 20px">
            <template #title>
              <div>使用说明：选择应用后输入客户的机器码，选择对应套餐即可生成授权码。</div>
            </template>
          </el-alert>

          <el-form label-width="100px" label-position="top">
            <el-form-item label="第一步：选择应用">
              <el-select
                v-model="form.app_code"
                placeholder="请选择应用"
                style="width: 100%"
                size="large"
                @change="onAppChange"
              >
                <el-option v-for="app in apps" :key="app.app_code" :label="`${app.app_name} (${app.app_code})`" :value="app.app_code" />
              </el-select>
            </el-form-item>

            <el-form-item label="第二步：输入机器码">
              <el-input
                v-model="form.machine_code"
                placeholder="格式如: ABCD-1234-EFGH-5678"
                size="large"
                clearable
              >
                <template #prefix>
                  <el-icon><Monitor /></el-icon>
                </template>
              </el-input>
            </el-form-item>

            <el-form-item label="第三步：选择套餐">
              <div v-if="plans.length === 0 && form.app_code" style="color: #909399">
                暂无可用套餐
              </div>
              <el-radio-group v-model="form.plan_id" style="width: 100%">
                <el-radio
                  v-for="plan in plans"
                  :key="plan.id"
                  :value="plan.id"
                  style="margin-bottom: 12px; width: 100%"
                  border
                >
                  <span style="font-weight: 600">{{ plan.plan_name }}</span>
                  <span style="color: #f56c6c; margin-left: 8px">{{ Number(plan.price).toFixed(2) }} 元</span>
                  <span style="color: #909399; margin-left: 8px">{{ plan.duration_days }} 天</span>
                </el-radio>
              </el-radio-group>
            </el-form-item>

            <el-form-item>
              <el-button
                type="primary"
                size="large"
                :loading="generating"
                :disabled="!canGenerate"
                style="width: 100%"
                @click="handleGenerate"
              >
                <el-icon><Key /></el-icon> 生成授权码
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>

      <!-- 右侧：结果展示 -->
      <el-col :span="10">
        <el-card v-if="result" shadow="hover" class="result-card">
          <template #header>
            <span style="font-size: 16px; font-weight: 600; color: #67c23a">授权码已生成</span>
          </template>

          <el-result icon="success" title="生成成功" sub-title="请将授权码提供给用户">
            <template #extra>
              <div style="text-align: left; width: 100%">
                <el-descriptions :column="1" border>
                  <el-descriptions-item label="授权码">
                    <div style="display: flex; align-items: center; gap: 8px">
                      <code style="font-size: 14px; word-break: break-all">{{ result.license_code }}</code>
                      <el-button type="primary" link @click="copyCode">
                        <el-icon><CopyDocument /></el-icon> 复制
                      </el-button>
                    </div>
                  </el-descriptions-item>
                  <el-descriptions-item label="套餐">{{ result.plan_name }}</el-descriptions-item>
                  <el-descriptions-item label="到期日期">
                    <el-tag type="warning">{{ result.expire_date }}</el-tag>
                  </el-descriptions-item>
                  <el-descriptions-item label="订单号">{{ result.order_no }}</el-descriptions-item>
                </el-descriptions>
              </div>
            </template>
          </el-result>
        </el-card>

        <el-card v-else shadow="hover">
          <el-empty description="请在左侧填写信息并生成授权码" />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed } from 'vue'
import { ElMessage } from 'element-plus'
import request from '../utils/request'

const apps = ref<any[]>([])
const plans = ref<any[]>([])
const generating = ref(false)
const result = ref<any>(null)

const form = reactive({
  app_code: '',
  machine_code: '',
  plan_id: null as number | null,
})

const canGenerate = computed(() => form.app_code && form.machine_code && form.plan_id)

async function fetchApps() {
  const res = await request.get('/admin/apps')
  apps.value = res.data
}

async function onAppChange() {
  form.plan_id = null
  result.value = null
  if (!form.app_code) {
    plans.value = []
    return
  }
  try {
    const res = await request.get('/admin/keygen/plans', { params: { app_code: form.app_code } })
    plans.value = res.data
  } catch {
    plans.value = []
  }
}

async function handleGenerate() {
  if (!canGenerate.value) return
  generating.value = true
  try {
    const res = await request.post('/admin/keygen/generate', {
      app_code: form.app_code,
      machine_code: form.machine_code,
      plan_id: form.plan_id,
    })
    result.value = res.data
    ElMessage.success('授权码生成成功')
  } catch {
    // 错误已在 request.ts 中处理
  } finally {
    generating.value = false
  }
}

async function copyCode() {
  if (!result.value?.license_code) return
  try {
    await navigator.clipboard.writeText(result.value.license_code)
    ElMessage.success('已复制到剪贴板')
  } catch {
    ElMessage.error('复制失败，请手动复制')
  }
}

// 初始化加载应用列表
fetchApps()
</script>

<style scoped>
.result-card :deep(.el-result) {
  padding: 20px 0;
}

.result-card :deep(.el-result__extra) {
  width: 100%;
}
</style>
