import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'Login',
      component: () => import('../views/Login.vue'),
    },
    {
      path: '/',
      component: () => import('../views/Layout.vue'),
      meta: { requiresAuth: true },
      redirect: '/dashboard',
      children: [
        {
          path: 'dashboard',
          name: 'Dashboard',
          component: () => import('../views/Dashboard.vue'),
          meta: { title: '控制台' },
        },
        {
          path: 'apps',
          name: 'Apps',
          component: () => import('../views/Apps.vue'),
          meta: { title: '应用管理' },
        },
        {
          path: 'plans',
          name: 'Plans',
          component: () => import('../views/Plans.vue'),
          meta: { title: '套餐管理' },
        },
        {
          path: 'orders',
          name: 'Orders',
          component: () => import('../views/Orders.vue'),
          meta: { title: '订单管理' },
        },
        {
          path: 'channels',
          name: 'Channels',
          component: () => import('../views/Channels.vue'),
          meta: { title: '支付渠道' },
        },
        {
          path: 'keygen',
          name: 'Keygen',
          component: () => import('../views/Keygen.vue'),
          meta: { title: '授权生成' },
        },
        {
          path: 'config',
          name: 'Config',
          component: () => import('../views/Config.vue'),
          meta: { title: '系统配置' },
        },
      ],
    },
  ],
})

// 导航守卫
router.beforeEach((to, _from, next) => {
  const token = localStorage.getItem('token')
  if (to.meta.requiresAuth && !token) {
    next('/login')
  } else if (to.path === '/login' && token) {
    next('/dashboard')
  } else {
    next()
  }
})

export default router
