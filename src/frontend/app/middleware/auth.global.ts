export default defineNuxtRouteMiddleware(async (to) => {
  const { isAuthenticated, user, fetchUser } = useAuth()

  if (to.path === '/login') {
    return isAuthenticated.value ? navigateTo('/') : undefined
  }

  if (!isAuthenticated.value) {
    return navigateTo({ path: '/login', query: { redirect: to.fullPath } })
  }

  if (!user.value) {
    try {
      await fetchUser()
    }
    catch {
      // The API client already cleared the session if refresh failed.
      if (!isAuthenticated.value) return navigateTo({ path: '/login', query: { redirect: to.fullPath } })
      // Transient error (e.g. network): let the page render and show its own error state.
    }
  }

  const { company, loadCompany } = useCompany()
  if (!company.value) {
    try {
      await loadCompany()
    }
    catch {
      // Same as above: pages show their own state when there is no company.
    }
  }
})
