<template>
  <div>
    <div style="margin-bottom: 16px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap">
      <el-select v-model="filters.app_id" placeholder="筛选应用" clearable style="width: 180px" @change="fetchOrders">
        <el-option v-for="app in apps" :key="app.id" :label="app.app_name" :value="app.id" />
      </el-select>
      <el-select v-model="filters.status" placeholder="订单状态" clearable style="width: 140px" @change="fetchOrders">
        <el-option label="待支付" value="pending" />
        <el-option label="已支付" value="paid" />
        <el-option label="无效订单" value="closed" />
        <el-option label="已退款" value="refunded" />
      </el-select>
      <el-input v-model="filters.order_no" placeholder="订单号搜索" clearable style="width: 240px" @clear="fetchOrders" @keyup.enter="fetchOrders" />
      <el-button type="primary" @click="fetchOrders">搜索</el-button>
    </div>

    <el-table :data="orders" v-loading="loading" border stripe @row-click="showDetail">
      <el-table-column prop="order_no" label="订单号" width="200" />
      <el-table-column prop="app_name" label="应用" width="140" />
      <el-table-column prop="plan_name" label="套餐" width="140" />
      <el-table-column prop="cpu_id" label="机器码" width="180" show-overflow-tooltip />
      <el-table-column prop="amount" label="金额(元)" width="100" align="right">
        <template #default="{ row }">
          {{ Number(row.amount).toFixed(2) }}
        </template>
      </el-table-column>
      <el-table-column label="支付渠道" width="110" align="center">
        <template #default="{ row }">
          {{ row.channel_name || '-' }}
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100" align="center">
        <template #default="{ row }">
          <el-tag :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="license_code" label="授权码" width="200" show-overflow-tooltip />
      <el-table-column prop="expire_date" label="到期日期" width="120" />
      <el-table-column prop="created_at" label="创建时间" width="180" />
    </el-table>

    <div style="margin-top: 16px; display: flex; justify-content: flex-end">
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :total="total"
        :page-sizes="[10, 20, 50]"
        layout="total, sizes, prev, pager, next"
        @size-change="fetchOrders"
        @current-change="fetchOrders"
      />
    </div>

    <el-dialog v-model="dialogVisible" title="订单详情" width="700px" destroy-on-close>
      <el-descriptions v-if="detail" :column="2" border class="order-detail">
        <el-descriptions-item label="订单号" :span="2">{{ detail.order_no }}</el-descriptions-item>
        <el-descriptions-item label="应用">{{ detail.app_name }}</el-descriptions-item>
        <el-descriptions-item label="套餐">{{ detail.plan_name }}</el-descriptions-item>
        <el-descriptions-item label="金额">{{ Number(detail.amount).toFixed(2) }} 元</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="statusTagType(detail.status)">{{ statusLabel(detail.status) }}</el-tag>
          <el-tag v-if="detail.refund_status === 'partial'" type="warning" size="small" style="margin-left: 4px">部分退款</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="支付渠道">{{ detail.channel_name || '-' }}</el-descriptions-item>
        <el-descriptions-item label="订单来源">{{ sourceLabel(detail.source) }}</el-descriptions-item>
        <el-descriptions-item label="机器码" :span="2">{{ detail.cpu_id }}</el-descriptions-item>
        <el-descriptions-item label="授权码" :span="2">{{ detail.license_code || '-' }}</el-descriptions-item>
        <el-descriptions-item label="到期日期">{{ detail.expire_date || '-' }}</el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ detail.created_at }}</el-descriptions-item>
        <el-descriptions-item label="更新时间" :span="2">{{ detail.updated_at || '-' }}</el-descriptions-item>
      </el-descriptions>

      <!-- 退款记录 -->
      <div v-if="refundData.records.length > 0" style="margin-top: 16px">
        <div style="margin-bottom: 8px; font-weight: bold; font-size: 14px">
          退款记录（已退 {{ refundData.refunded_total.toFixed(2) }} / {{ refundData.order_amount.toFixed(2) }} 元）
        </div>
        <el-table :data="refundData.records" border size="small">
          <el-table-column prop="out_refund_no" label="退款单号" width="220" show-overflow-tooltip />
          <el-table-column label="退款金额" width="100" align="right">
            <template #default="{ row }">{{ Number(row.refund_amount).toFixed(2) }} 元</template>
          </el-table-column>
          <el-table-column label="状态" width="100" align="center">
            <template #default="{ row }">
              <el-tag :type="row.status === 'refunded' ? 'success' : 'warning'" size="small">
                {{ row.status === 'refunded' ? '已到账' : '退款中' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="reason" label="原因" show-overflow-tooltip />
          <el-table-column prop="created_at" label="申请时间" width="170" />
        </el-table>
      </div>

      <template #footer>
        <div style="display: flex; justify-content: flex-end; gap: 12px">
          <el-button v-if="detail?.status === 'pending'" type="warning" @click="handleClose">关闭订单</el-button>
          <el-button v-if="detail?.status === 'paid' && detail?.refund_status !== 'refunded'" type="danger" @click="handleRefund">退款</el-button>
          <el-button v-if="refundData.records.length > 0" type="info" @click="handleSyncRefund">同步退款状态</el-button>
          <el-button @click="dialogVisible = false">关闭</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../utils/request'

const route = useRoute()

const loading = ref(false)
const orders = ref<any[]>([])
const apps = ref<any[]>([])
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)
const dialogVisible = ref(false)
const detail = ref<any>(null)
const refundData = reactive<{ order_amount: number; refunded_total: number; records: any[] }>({
  order_amount: 0,
  refunded_total: 0,
  records: [],
})

const filters = reactive({
  app_id: '' as number | '',
  status: '',
  order_no: '',
})

function statusTagType(status: string) {
  const map: Record<string, string> = { pending: 'warning', paid: 'success', closed: 'info', refunded: 'danger' }
  return map[status] || 'info'
}

function statusLabel(status: string) {
  const map: Record<string, string> = { pending: '待支付', paid: '已支付', closed: '无效订单', refunded: '已退款' }
  return map[status] || status
}

function sourceLabel(source: string) {
  const map: Record<string, string> = { payment: '在线支付', keygen: '注册码兑换' }
  return map[source] || source || '-'
}

async function fetchApps() {
  const res = await request.get('/admin/apps')
  apps.value = res.data
}

async function fetchOrders() {
  loading.value = true
  try {
    const params: any = { page: page.value, page_size: pageSize.value }
    if (filters.app_id) params.app_id = filters.app_id
    if (filters.status) params.status = filters.status
    if (filters.order_no) params.order_no = filters.order_no
    const res = await request.get('/admin/orders', { params })
    orders.value = res.data?.items || res.data?.list || []
    total.value = res.data?.total || 0
  } finally {
    loading.value = false
  }
}

async function showDetail(row: any) {
  try {
    const res = await request.get(`/admin/orders/${row.id}`)
    detail.value = res.data
    dialogVisible.value = true
    // 加载退款记录
    fetchRefundRecords(row.id)
  } catch {
    detail.value = row
    dialogVisible.value = true
  }
}

async function fetchRefundRecords(orderId: number) {
  try {
    const res = await request.get('/admin/refund/records', { params: { order_id: orderId } })
    refundData.order_amount = res.data?.order_amount || 0
    refundData.refunded_total = res.data?.refunded_total || 0
    refundData.records = res.data?.records || []
  } catch {
    refundData.records = []
  }
}

async function handleClose() {
  if (!detail.value) return
  try {
    await ElMessageBox.confirm('确定要关闭此订单吗？', '确认操作', { type: 'warning' })
    await request.post(`/admin/orders/${detail.value.id}/close`)
    ElMessage.success('订单已关闭')
    dialogVisible.value = false
    fetchOrders()
  } catch {}
}

function handleRefund() {
  if (!detail.value) return
  const orderAmount = Number(detail.value.amount)
  const remaining = roundTo2(orderAmount - refundData.refunded_total)
  const maxStr = remaining.toFixed(2)
  ElMessageBox.prompt(`剩余可退 ${maxStr} 元，留空则退全部剩余`, '确认退款', {
    confirmButtonText: '确认退款',
    cancelButtonText: '取消',
    inputPlaceholder: `退款金额（最多 ${maxStr}）`,
    inputPattern: /^$|^\d+(\.\d{1,2})?$/,
    inputErrorMessage: '请输入正确金额，最多两位小数',
  }).then(async ({ value }) => {
    try {
      const payload: any = { order_id: detail.value.id, refund_reason: '' }
      if (value && Number(value) > 0) {
        payload.refund_amount = Number(value)
      }
      await request.post('/admin/refund/apply', payload)
      ElMessage.success('退款申请已提交，微信处理中')
      dialogVisible.value = false
      fetchOrders()
    } catch (err: any) {
      ElMessage.error(err.response?.data?.detail || '退款申请失败')
    }
  }).catch(() => {})
}

function roundTo2(n: number) {
  return Math.round(n * 100) / 100
}

async function handleSyncRefund() {
  if (!detail.value) return
  try {
    const res = await request.post('/admin/refund/sync', null, { params: { order_id: detail.value.id } })
    const synced = res.data?.synced || []
    if (synced.length === 0) {
      ElMessage.info('没有需要同步的退款记录')
    } else {
      const successCount = synced.filter((s: any) => s.status === 'SUCCESS').length
      if (successCount > 0) {
        ElMessage.success(`${successCount} 笔退款已到账`)
      } else {
        ElMessage.info('退款仍在处理中，请稍后再查')
      }
    }
    // 刷新订单详情和退款记录
    const orderRes = await request.get(`/admin/orders/${detail.value.id}`)
    detail.value = orderRes.data
    fetchRefundRecords(detail.value.id)
  } catch (err: any) {
    ElMessage.error(err.response?.data?.detail || '同步退款状态失败')
  }
}

onMounted(() => {
  const status = route.query.status as string
  if (status) {
    filters.status = status
  }
  fetchApps()
  fetchOrders()
})
</script>

<style scoped>
.order-detail :deep(.el-descriptions__label) {
  white-space: nowrap;
  width: 80px;
  min-width: 80px;
}
.order-detail :deep(.el-descriptions__content) {
  word-break: break-all;
}
</style>
