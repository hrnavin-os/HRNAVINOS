import { apiClient } from '@/services/apiClient'
import { tokenStorage } from '@/utils/tokenStorage'

export const authService = {
  // portal: 'student' from the Student login page, which signs in students only.
  // code: the authenticator app's, for an account with two-step sign-in.
  async login(email, password, { portal, code } = {}) {
    const { data } = await apiClient.post('/auth/login', {
      email,
      password,
      ...(portal && { portal }),
      ...(code && { code }),
    })
    tokenStorage.setTokens(data)
    return data
  },

  async logout() {
    const refreshToken = tokenStorage.getRefreshToken()
    try {
      if (refreshToken) {
        await apiClient.post('/auth/logout', { refresh_token: refreshToken })
      }
    } finally {
      tokenStorage.clear()
    }
  },

  async fetchCurrentUser() {
    const { data } = await apiClient.get('/auth/me')
    return data
  },

  async changePassword(currentPassword, newPassword) {
    const { data } = await apiClient.post('/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    })
    tokenStorage.setTokens(data)
    return data
  },

  async startTwoFactor() {
    const { data } = await apiClient.post('/auth/two-factor/setup')
    return data
  },

  async enableTwoFactor(code) {
    const { data } = await apiClient.post('/auth/two-factor/enable', { code: code.trim() })
    return data
  },

  async disableTwoFactor(password, code) {
    const { data } = await apiClient.post('/auth/two-factor/disable', { password, code: code.trim() })
    return data
  },
}
