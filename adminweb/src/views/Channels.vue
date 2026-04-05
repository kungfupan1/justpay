<template>
  <div>
    <div style="margin-bottom: 16px">
      <el-button type="primary" @click="openDialog()">
        <el-icon><Plus /></el-icon> 新增渠道
      </el-button>
    </div>

    <el-table :data="channels" v-loading="loading" border stripe>
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="channel_code" label="渠道编码" width="140" />
      <el-table-column prop="channel_name" label="渠道名称" width="140" />
      <el-table-column prop="channel_type" label="渠道类型" width="120">
        <template #default="{ row }">
          <el-tag>{{ channelTypeLabel(row.channel_type) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="配置" min-width="200" show-overflow-tooltip>
        <template #default="{ row }">
          <span style="font-family: monospace; font-size: 12px">
            {{ maskConfig(row.config) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="80" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'">
            {{ row.is_active ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link @click="openDialog(row)">编辑</el-button>
          <el-popconfirm title="确定删除？有应用引用时不可删除。" @confirm="handleDelete(row.id)">
            <template #reference>
              <el-button type="danger" link>删除</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑渠道' : '新增渠道'" width="640px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <el-form-item label="渠道编码" prop="channel_code">
          <el-input v-model="form.channel_code" :disabled="isEdit" placeholder="如: wechat, alipay" />
        </el-form-item>
        <el-form-item label="渠道名称" prop="channel_name">
          <el-input v-model="form.channel_name" placeholder="如: 微信支付-主商户" />
        </el-form-item>
        <el-form-item label="渠道类型" prop="channel_type">
          <el-select v-model="form.channel_type" placeholder="请选择" style="width: 100%" @change="fillTemplate">
            <el-option label="微信支付" value="wechat_pay" />
            <el-option label="支付宝" value="alipay" />
          </el-select>
        </el-form-item>

        <!-- 配置说明（可展开/收起） -->
        <el-form-item label="">
          <el-collapse>
            <el-collapse-item title="配置说明 & JSON 模板" name="help">
              <div v-if="form.channel_type === 'wechat_pay'" class="config-help">
                <p><b>微信 Native 支付（API v3）所需字段：</b></p>
                <el-table :data="wechatFields" size="small" border style="margin-bottom: 12px">
                  <el-table-column prop="field" label="字段" width="130" />
                  <el-table-column prop="desc" label="说明" />
                  <el-table-column prop="where" label="从哪获取" width="200" />
                </el-table>
                <p style="color: #e6a23c; font-size: 12px">
                  获取步骤：登录 pay.weixin.qq.com → API安全 → 申请API证书 → 下载证书文件包
                </p>
                <el-button size="small" @click="fillWechatTemplate">填入模板</el-button>
              </div>
              <div v-else-if="form.channel_type === 'alipay'" class="config-help">
                <p><b>支付宝所需字段：</b></p>
                <el-table :data="alipayFields" size="small" border style="margin-bottom: 12px">
                  <el-table-column prop="field" label="字段" width="130" />
                  <el-table-column prop="desc" label="说明" />
                  <el-table-column prop="where" label="从哪获取" width="200" />
                </el-table>
                <el-button size="small" @click="fillAlipayTemplate">填入模板</el-button>
              </div>
              <div v-else style="color: #909399">请先选择渠道类型</div>
            </el-collapse-item>
          </el-collapse>
        </el-form-item>

        <el-form-item label="配置(JSON)" prop="config">
          <el-input
            v-model="form.config"
            type="textarea"
            :rows="8"
            placeholder="点击上方「填入模板」自动填充"
            style="font-family: monospace"
          />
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
const channels = ref<any[]>([])
const formRef = ref<FormInstance>()

const form = reactive({
  channel_code: '',
  channel_name: '',
  channel_type: '',
  config: '',
  is_active: true,
})

const rules = {
  channel_code: [{ required: true, message: '请输入渠道编码', trigger: 'blur' }],
  channel_name: [{ required: true, message: '请输入渠道名称', trigger: 'blur' }],
  channel_type: [{ required: true, message: '请选择渠道类型', trigger: 'change' }],
}

// 微信支付字段说明
const wechatFields = [
  { field: 'mch_id', desc: '微信支付商户号', where: '商户平台首页可见' },
  { field: 'app_id', desc: '公众号/小程序 APPID（Native 可不填）', where: '微信公众号/小程序后台' },
  { field: 'api_v2_key', desc: 'APIv2 密钥（32位）', where: '商户平台 → API安全 → 设置API密钥' },
  { field: 'api_v3_key', desc: 'APIv3 密钥（32位）', where: '商户平台 → API安全 → 设置APIv3密钥' },
  { field: 'serial_no', desc: '商户API证书序列号', where: '商户平台 → API安全 → 管理证书' },
  { field: 'private_key', desc: '商户API证书私钥', where: '下载证书文件包中 apiclient_key.pem 内容' },
  { field: 'notify_url', desc: '回调地址（默认自动配置，无需填写，除非使用自定义回调）', where: '由系统根据 BASE_URL 自动生成' },
]

// 支付宝字段说明
const alipayFields = [
  { field: 'app_id', desc: '支付宝应用 APPID', where: 'open.alipay.com 应用列表' },
  { field: 'private_key', desc: '应用私钥（RSA2）', where: '密钥工具生成' },
  { field: 'alipay_public_key', desc: '支付宝公钥', where: '开放平台 → 应用详情 → 接口加签方式' },
  { field: 'notify_url', desc: '回调地址（默认自动配置，无需填写，除非使用自定义回调）', where: '由系统根据 BASE_URL 自动生成' },
]

function channelTypeLabel(type: string) {
  const map: Record<string, string> = { wechat_pay: '微信支付', alipay: '支付宝' }
  return map[type] || type
}

function maskConfig(config: any) {
  if (!config) return ''
  const obj = typeof config === 'string' ? JSON.parse(config) : config
  const masked = { ...obj }
  for (const key of ['private_key', 'api_v2_key', 'api_v3_key', 'alipay_public_key']) {
    if (masked[key] && masked[key].length > 8) {
      masked[key] = masked[key].substring(0, 4) + '***' + masked[key].substring(masked[key].length - 4)
    }
  }
  return JSON.stringify(masked)
}

function fillTemplate() {
  // 切换渠道类型时自动填入空模板
  if (!isEdit.value && !form.config) {
    if (form.channel_type === 'wechat_pay') fillWechatTemplate()
    else if (form.channel_type === 'alipay') fillAlipayTemplate()
  }
}

function fillWechatTemplate() {
  form.config = JSON.stringify({
    mch_id: '',
    app_id: '',
    api_v2_key: '',
    api_v3_key: '',
    serial_no: '',
    private_key: '',
    notify_url: '',
  }, null, 2)
}

function fillAlipayTemplate() {
  form.config = JSON.stringify({
    app_id: '',
    private_key: '',
    alipay_public_key: '',
    notify_url: '',
  }, null, 2)
}

async function fetchChannels() {
  loading.value = true
  try {
    const res = await request.get('/admin/channels')
    channels.value = res.data
  } finally {
    loading.value = false
  }
}

function openDialog(row?: any) {
  isEdit.value = !!row
  if (row) {
    editId.value = row.id
    Object.assign(form, {
      channel_code: row.channel_code,
      channel_name: row.channel_name,
      channel_type: row.channel_type,
      config: typeof row.config === 'object' ? JSON.stringify(row.config, null, 2) : (row.config || ''),
      is_active: !!row.is_active,
    })
  } else {
    editId.value = 0
    Object.assign(form, { channel_code: '', channel_name: '', channel_type: '', config: '', is_active: true })
  }
  dialogVisible.value = true
}

async function handleSave() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  let configObj: any = {}
  if (form.config) {
    try {
      configObj = JSON.parse(form.config)
    } catch {
      // 可能是 private_key 等字段含原始换行导致 JSON 断裂，自动修复 PEM 换行
      try {
        const fixed = form.config.replace(
          /"(private_key|alipay_public_key)"\s*:\s*"([\s\S]*?)"\s*([,}])/g,
          (_, key, val, suffix) => `"${key}": "${val.replace(/\r?\n/g, '\\n')}"${suffix}`
        )
        configObj = JSON.parse(fixed)
      } catch {
        ElMessage.error('配置必须是有效的 JSON 格式')
        return
      }
    }
  }

  saving.value = true
  try {
    const payload = { ...form, config: configObj }
    if (isEdit.value) {
      await request.put(`/admin/channels/${editId.value}`, payload)
      ElMessage.success('更新成功')
    } else {
      await request.post('/admin/channels', payload)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    fetchChannels()
  } finally {
    saving.value = false
  }
}

async function handleDelete(id: number) {
  try {
    await request.delete(`/admin/channels/${id}`)
    ElMessage.success('删除成功')
    fetchChannels()
  } catch {
    // 错误已在 request.ts 中处理
  }
}

onMounted(fetchChannels)
</script>

<style scoped>
.config-help p {
  margin: 4px 0;
  font-size: 13px;
  line-height: 1.6;
}
</style>
