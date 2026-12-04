import React, { createContext, useContext, useState, useEffect } from 'react';

export const API_BASE_URL = import.meta.env.VITE_API_URL || (
  window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
    ? 'http://localhost:8000'
    : 'https://ecom-ml-backend.onrender.com'
);

export interface User {
  id: number;
  username: string;
  email: string;
  full_name: string;
  phone_number: string | null;
  status: 'active' | 'inactive';
  is_admin: boolean;
  sponsor_id: number | null;
  parent_id: number | null;
  sponsor_username: string | null;
  parent_username: string | null;
  position: 'left' | 'right' | null;
  left_child_id: number | null;
  right_child_id: number | null;
  personal_sw: number;
  pending_sw?: number;
  left_leg_sw: number;
  right_leg_sw: number;
  total_left_sw: number;
  total_right_sw: number;
  total_matched_sw: number;
  left_100_nodes?: number;
  right_100_nodes?: number;
  left_combined_sw?: number;
  right_combined_sw?: number;
  wallet_balance: number;
  current_level: number;
  level_name: string;
  created_at: string;
  activated_at?: string | null;
  ref_token_left?: string;
  ref_token_right?: string;
  bank_account_holder?: string | null;
  bank_name?: string | null;
  bank_account_number?: string | null;
  bank_ifsc?: string | null;
  bank_branch?: string | null;
  upi_id?: string | null;
  pan_number?: string | null;
  package_plan?: string | null;
  package_tier?: number;
  package_status?: string;
  cash_purchase_wallet_balance?: number;
  purchase_wallet_balance?: number;
  package_earnings_total?: number;
  package_left_count?: number;
  package_right_count?: number;
  package_first_pair_done?: boolean;
  package_matched_pairs?: number;
  package_joined_at?: string | null;
  franchise_tier?: number;
  franchise_status?: string;
  franchise_earnings_total?: number;
  franchise_cap_limit?: number;
  franchise_joined_at?: string | null;
}

export interface PackageOrder {
  id: number;
  user_id: number;
  user_username?: string;
  user_full_name?: string;
  plan_type: 'plan_a' | 'plan_b' | 'franchise_25k' | 'franchise_50k' | 'franchise_100k' | 'franchise';
  tier_amount: number;
  status: 'pending' | 'approved' | 'rejected';
  payment_method?: string;
  upi_trans_id?: string;
  upi_payer_vpa?: string;
  payment_proof_url?: string;
  cash_wallet_credited: number;
  purchase_wallet_credited: number;
  sw_credited?: number;
  shipping_name?: string;
  shipping_address?: string;
  shipping_city?: string;
  shipping_state?: string;
  shipping_zip?: string;
  shipping_phone?: string;
  admin_notes?: string;
  created_at: string;
  approved_at?: string | null;
}

export interface MonthlyCashback {
  id: number;
  user_id: number;
  user_username?: string;
  package_order_id?: number | null;
  plan_type: string;
  monthly_amount: number;
  total_months: number;
  months_paid: number;
  status: 'active' | 'completed' | 'paused';
  reward_target?: 'cash' | 'product_wallet' | 'franchise_roi';
  direct_referrals_count: number;
  last_payout_at?: string | null;
  next_payout_at?: string | null;
  created_at: string;
}

export interface UserProfileUpdateData {
  full_name?: string;
  phone_number?: string;
  bank_account_holder?: string;
  bank_name?: string;
  bank_account_number?: string;
  bank_ifsc?: string;
  bank_branch?: string;
  upi_id?: string;
  pan_number?: string;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<User | null>;
  logout: () => void;
  register: (
    username: string,
    email: string,
    password: string,
    fullName: string,
    phoneNumber: string,
    sponsorUsername: string,
    position: 'left' | 'right',
    token?: string
  ) => Promise<User>;
  updateProfile: (profileData: UserProfileUpdateData) => Promise<User>;
  refreshUser: () => Promise<User | null>;
}


const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(localStorage.getItem('mlm_token'));
  const [loading, setLoading] = useState(true);

  const fetchUserProfile = async (authToken: string): Promise<User | null> => {
    try {
      const response = await fetch(`${API_BASE_URL}/users/me`, {
        headers: {
          Authorization: `Bearer ${authToken}`,
        },
      });
      if (response.ok) {
        const userData = await response.json();
        setUser(userData);
        return userData;
      } else {
        // Token is invalid/expired
        logout();
        return null;
      }
    } catch (error) {
      console.error('Error fetching user profile:', error);
      setUser(null);
      return null;
    }
  };

  useEffect(() => {
    const initAuth = async () => {
      if (token) {
        await fetchUserProfile(token);
      }
      setLoading(false);
    };
    initAuth();
  }, [token]);

  const login = async (username: string, password: string): Promise<User | null> => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.append('username', username);
      params.append('password', password);

      const response = await fetch(`${API_BASE_URL}/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: params.toString(),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Login failed');
      }

      const data = await response.json();
      localStorage.setItem('mlm_token', data.access_token);
      setToken(data.access_token);
      return await fetchUserProfile(data.access_token);
    } catch (error) {
      setLoading(false);
      throw error;
    }
  };

  const logout = () => {
    localStorage.removeItem('mlm_token');
    setToken(null);
    setUser(null);
  };

  const register = async (
    username: string,
    email: string,
    password: string,
    fullName: string,
    phoneNumber: string,
    sponsorUsername: string,
    position: 'left' | 'right',
    token?: string
  ): Promise<User> => {
    const payload = {
      username,
      email,
      password,
      full_name: fullName,
      phone_number: phoneNumber,
      sponsor_username: sponsorUsername || null,
      position,
      token: token || null,
    };

    const response = await fetch(`${API_BASE_URL}/auth/register`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      const errorData = await response.json();
      let message = 'Registration failed';
      if (typeof errorData.detail === 'string') {
        message = errorData.detail;
      } else if (Array.isArray(errorData.detail)) {
        message = errorData.detail.map((e: any) => e.msg || e.message).join(', ');
      }
      throw new Error(message);
    }

    return response.json();
  };

  const updateProfile = async (profileData: UserProfileUpdateData): Promise<User> => {
    if (!token) throw new Error('Not authenticated');

    const response = await fetch(`${API_BASE_URL}/users/me/profile`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(profileData),
    });

    if (!response.ok) {
      const errorData = await response.json();
      let message = 'Failed to update profile';
      if (typeof errorData.detail === 'string') {
        message = errorData.detail;
      } else if (Array.isArray(errorData.detail)) {
        message = errorData.detail.map((e: any) => e.msg || e.message).join(', ');
      }
      throw new Error(message);
    }

    const updatedUser: User = await response.json();
    setUser(updatedUser);
    return updatedUser;
  };

  const refreshUser = async (): Promise<User | null> => {
    if (!token) return null;
    return fetchUserProfile(token);
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, logout, register, updateProfile, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
