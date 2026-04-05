<template>
  <div class="dashboard">
    <el-row :gutter="20">
      <el-col :span="6">
        <el-card shadow="hover">
          <el-statistic title="应用数量" :value="stats.appCount" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <el-statistic title="套餐数量" :value="stats.planCount" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <el-statistic title="支付渠道" :value="stats.channelCount" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <el-statistic title="订单总数" :value="stats.orderTotal" />
        </el-card>
      </el-col>
    </el-row>
    <el-row :gutter="20" style="margin-top: 20px">
      <el-col :span="8">
        <el-card shadow="hover">
          <el-statistic title="待支付订单" :value="stats.pendingOrders">
            <template #suffix>
              <el-tag type="warning" size="small">待支付</el-tag>
            </template>
          </el-statistic>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="hover">
          <el-statistic title="已支付订单" :value="stats.paidOrders">
            <template #suffix>
              <el-tag type="success" size="small">已支付</el-tag>
            </template>
          </el-statistic>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="hover">
          <el-statistic title="已关闭订单" :value="stats.closedOrders">
            <template #suffix>
              <el-tag type="info" size="small">已关闭</el-tag>
            </template>
          </el-statistic>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { reactive, onMounted } from 'vue'
import request from '../utils/request'

const stats = reactive({
  appCount: 0,
  planCount: 0,
  channelCount: 0,
  orderTotal: 0,
  pendingOrders: 0,
  paidOrders: 0,
  closedOrders: 0,
})

async function fetchStats() {
  try {
    const [apps, plans, channels, ordersAll, ordersPending, ordersPaid, ordersClosed] = await Promise.all([
      request.get('/admin/apps'),
      request.get('/admin/plans'),
      request.get('/admin/channels'),
      request.get('/admin/orders', { params: { page: 1, page_size: 1 } }),
      request.get('/admin/orders', { params: { page: 1, page_size: 1, status: 'pending' } }),
      request.get('/admin/orders', { params: { page: 1, page_size: 1, status: 'paid' } }),
      request.get('/admin/orders', { params: { page: 1, page_size: 1, status: 'closed' } }),
    ])
    stats.appCount = apps.data?.length || 0
    stats.planCount = plans.data?.length || 0
    stats.channelCount = channels.data?.length || 0
    stats.orderTotal = ordersAll.data?.total || 0
    stats.pendingOrders = ordersPending.data?.total || 0
    stats.paidOrders = ordersPaid.data?.total || 0
    stats.closedOrders = ordersClosed.data?.total || 0
  } catch {
    // 静默处理
  }
}

onMounted(fetchStats)
</script>
