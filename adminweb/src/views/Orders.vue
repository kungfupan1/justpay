<template>
  <div>
    <div style="margin-bottom: 16px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap">
      <el-select v-model="filters.app_id" placeholder="筛选应用" clearable style="width: 180px" @change="fetchOrders">
        <el-option v-for="app in apps" :key="app.id" :label="app.app_name" :value="app.id" />
      </el-select>
      <el-select v-model="filters.status" placeholder="订单状态" clearable style="width: 140px" @change="fetchOrders">
        <el-option label="待支付" value="pending" />
        <el-option label="已支付" value="paid" />
        <el-option label="已关闭" value="closed" />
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

    <el-drawer v-model="drawerVisible" title="订单详情" size="480px">
      <el-descriptions v-if="detail" :column="1" border>
        <el-descriptions-item label="订单号">{{ detail.order_no }}</el-descriptions-item>
        <el-descriptions-item label="应用">{{ detail.app_name }}</el-descriptions-item>
        <el-descriptions-item label="套餐">{{ detail.plan_name }}</el-descriptions-item>
        <el-descriptions-item label="机器码">{{ detail.cpu_id }}</el-descriptions-item>
        <el-descriptions-item label="金额">{{ Number(detail.amount).toFixed(2) }} 元</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="statusTagType(detail.status)">{{ statusLabel(detail.status) }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="授权码">{{ detail.license_code || '-' }}</el-descriptions-item>
        <el-descriptions-item label="到期日期">{{ detail.expire_date || '-' }}</el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ detail.created_at }}</el-descriptions-item>
        <el-descriptions-item label="更新时间">{{ detail.updated_at || '-' }}</el-descriptions-item>
      </el-descriptions>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import request from '../utils/request'

const loading = ref(false)
const orders = ref<any[]>([])
const apps = ref<any[]>([])
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)
const drawerVisible = ref(false)
const detail = ref<any>(null)

const filters = reactive({
  app_id: '' as number | '',
  status: '',
  order_no: '',
})

function statusTagType(status: string) {
  const map: Record<string, string> = { pending: 'warning', paid: 'success', closed: 'info' }
  return map[status] || 'info'
}

function statusLabel(status: string) {
  const map: Record<string, string> = { pending: '待支付', paid: '已支付', closed: '已关闭' }
  return map[status] || status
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
    drawerVisible.value = true
  } catch {
    detail.value = row
    drawerVisible.value = true
  }
}

onMounted(() => {
  fetchApps()
  fetchOrders()
})
</script>
