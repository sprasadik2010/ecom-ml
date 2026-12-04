import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth, API_BASE_URL, PackageOrder, MonthlyCashback } from '../context/AuthContext';
import {
  ShieldCheck,
  Award,
  Zap,
  Gift,
  CheckCircle2,
  Clock,
  ArrowRight,
  ExternalLink,
  Smartphone,
  AlertCircle,
  Sparkles,
  TrendingUp,
  RefreshCw,
  ShoppingBag,
  Layers,
  Wallet
} from 'lucide-react';
import confetti from 'canvas-confetti';
import paymentQrImage from '../assets/payment_qr.jpg';

type SelectedPlanType = 'plan_a' | 'franchise_25k' | 'franchise_50k' | 'franchise_100k';

const PLAN_AMOUNT_MAP: Record<SelectedPlanType, number> = {
  plan_a: 3000,
  franchise_25k: 25000,
  franchise_50k: 50000,
  franchise_100k: 100000,
};

const PLAN_LABEL_MAP: Record<SelectedPlanType, string> = {
  plan_a: 'Plan A: Instant Purchase (₹3,000)',
  franchise_25k: 'Silver Online Franchise (₹25,000)',
  franchise_50k: 'Gold Online Franchise (₹50,000)',
  franchise_100k: 'Diamond Online Franchise (₹1,00,000)',
};

export const Packages: React.FC = () => {
  const { user, token, refreshUser } = useAuth();
  const navigate = useNavigate();

  // Tab: 'plans' | 'history'
  const [activeTab, setActiveTab] = useState<'plans' | 'history'>('plans');

  // Plan B is temporarily hidden as requested by client
  const [selectedPlan, setSelectedPlan] = useState<SelectedPlanType | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successOrder, setSuccessOrder] = useState<PackageOrder | null>(null);

  // User package data
  const [myOrders, setMyOrders] = useState<PackageOrder[]>([]);
  const [myCashbacks, setMyCashbacks] = useState<MonthlyCashback[]>([]);
  const [packageSwConfig, setPackageSwConfig] = useState<{
    plan_a_sw: number;
    plan_b_sw: number;
    franchise_25k_sw: number;
    franchise_50k_sw: number;
    franchise_100k_sw: number;
    franchise_monthly_roi_pct: number;
    franchise_roi_months: number;
  }>({
    plan_a_sw: 0,
    plan_b_sw: 0,
    franchise_25k_sw: 125,
    franchise_50k_sw: 250,
    franchise_100k_sw: 500,
    franchise_monthly_roi_pct: 0,
    franchise_roi_months: 12,
  });
  const [loadingData, setLoadingData] = useState(false);

  // Form inputs for subscription
  const [upiTransId, setUpiTransId] = useState('');
  const [upiPayerVpa, setUpiPayerVpa] = useState('');
  const [paymentProofUrl, setPaymentProofUrl] = useState('');
  const [uploadingProof, setUploadingProof] = useState(false);

  const merchantUpiId = 'sharathponnammu@oksbi';
  const merchantUpiName = 'sharath kumar';

  // Fetch user package orders, cashbacks & SW config
  const fetchPackageData = async () => {
    if (!token) return;
    setLoadingData(true);
    try {
      const [ordersRes, cashbacksRes, configRes] = await Promise.all([
        fetch(`${API_BASE_URL}/packages/my-orders`, {
          headers: { Authorization: `Bearer ${token}` }
        }),
        fetch(`${API_BASE_URL}/packages/my-cashbacks`, {
          headers: { Authorization: `Bearer ${token}` }
        }),
        fetch(`${API_BASE_URL}/packages/config`, {
          headers: { Authorization: `Bearer ${token}` }
        })
      ]);

      if (ordersRes.ok) {
        const data = await ordersRes.json();
        setMyOrders(data);
      }
      if (cashbacksRes.ok) {
        const data = await cashbacksRes.json();
        setMyCashbacks(data);
      }
      if (configRes.ok) {
        const data = await configRes.json();
        setPackageSwConfig({
          plan_a_sw: Number(data.plan_a_sw || 0),
          plan_b_sw: Number(data.plan_b_sw || 0),
          franchise_25k_sw: Number(data.franchise_25k_sw ?? 125),
          franchise_50k_sw: Number(data.franchise_50k_sw ?? 250),
          franchise_100k_sw: Number(data.franchise_100k_sw ?? 500),
          franchise_monthly_roi_pct: Number(data.franchise_monthly_roi_pct || 0),
          franchise_roi_months: Number(data.franchise_roi_months || 12),
        });
      }
    } catch (err) {
      console.warn('Could not fetch package orders:', err);
    } finally {
      setLoadingData(false);
    }
  };

  useEffect(() => {
    fetchPackageData();
  }, [token]);

  const getUpiDeepLink = (planType: string, amount: number) => {
    const note = `Buyway_${planType.toUpperCase()}_Sub`;
    return `upi://pay?pa=${encodeURIComponent(merchantUpiId)}&pn=${encodeURIComponent(merchantUpiName)}&am=${amount.toFixed(2)}&cu=INR&tn=${encodeURIComponent(note)}`;
  };

  // Proof image upload
  const handleProofUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploadingProof(true);
    setError('');
    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch(`${API_BASE_URL}/packages/upload-proof`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: formData
      });
      if (res.ok) {
        const data = await res.json();
        setPaymentProofUrl(data.image_url);
      } else {
        setError('Failed to upload payment proof. Please enter the 12-digit UTR manually.');
      }
    } catch {
      setError('Failed to upload payment proof.');
    } finally {
      setUploadingProof(false);
    }
  };

  // Submit subscription
  const handleSubscribe = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) {
      navigate('/login');
      return;
    }

    if (!selectedPlan) return;
    if (submitting) return;

    if (!upiTransId.trim() && !paymentProofUrl) {
      setError('Please provide your 12-digit UPI Reference / UTR Number or upload payment proof screenshot.');
      return;
    }

    setSubmitting(true);
    setError('');

    try {
      const tierAmt = PLAN_AMOUNT_MAP[selectedPlan] || 3000.0;
      const payload = {
        plan_type: selectedPlan,
        tier_amount: tierAmt,
        payment_method: 'upi_qr',
        upi_trans_id: upiTransId.trim() || undefined,
        upi_payer_vpa: upiPayerVpa.trim() || undefined,
        payment_proof_url: paymentProofUrl || undefined
      };

      const res = await fetch(`${API_BASE_URL}/packages/subscribe`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify(payload)
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || 'Failed to submit package subscription');
      }

      const orderData: PackageOrder = await res.json();
      setSuccessOrder(orderData);
      setSelectedPlan(null);
      await refreshUser();
      fetchPackageData();

      // Confetti celebration
      try {
        confetti({
          particleCount: 100,
          spread: 70,
          origin: { y: 0.6 }
        });
      } catch {}

    } catch (err: any) {
      setError(err.message || 'Something went wrong. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  const isUserSubscribed = user?.package_status === 'active' || user?.package_status === 'capped';
  const hasFranchise = user?.franchise_status === 'active' || user?.franchise_status === 'capped';

  return (
    <div className="min-h-screen bg-[#FAF7F2] py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-6xl mx-auto space-y-8">
        <div className="flex items-center justify-between">
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-1.5 text-xs font-bold text-stone-600 hover:text-[#A8435D] bg-white px-3.5 py-2 rounded-xl border border-stone-200 shadow-xs transition"
          >
            ← Back to Dashboard
          </Link>
        </div>

        {/* Hero Header */}
        <div className="text-center space-y-3">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-100 text-amber-800 text-xs font-bold uppercase tracking-wider">
            <Sparkles className="w-4 h-4 text-amber-600" />
            Official ₹3,000 Business Starter Packages
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-[#251117] tracking-tight">
            Choose Your Joining Package
          </h1>
          <p className="text-sm sm:text-base text-stone-600 max-w-2xl mx-auto">
            Get instant products, purchase wallet credits for store discounts, lucrative binary pair matching,
            and up to ₹6,000 monthly cashback rewards.
          </p>

          {/* Navigation Tabs */}
          <div className="flex justify-center gap-2 pt-2">
            <button
              onClick={() => setActiveTab('plans')}
              className={`px-5 py-2 rounded-xl text-xs sm:text-sm font-bold transition-all shadow-sm ${
                activeTab === 'plans'
                  ? 'bg-amber-600 text-white shadow-amber-600/20'
                  : 'bg-white text-stone-700 hover:bg-stone-50 border border-stone-200'
              }`}
            >
              Package Plans
            </button>
            <button
              onClick={() => setActiveTab('history')}
              className={`px-5 py-2 rounded-xl text-xs sm:text-sm font-bold transition-all shadow-sm flex items-center gap-2 ${
                activeTab === 'history'
                  ? 'bg-amber-600 text-white shadow-amber-600/20'
                  : 'bg-white text-stone-700 hover:bg-stone-50 border border-stone-200'
              }`}
            >
              My Subscriptions & Cashbacks
              {myOrders.length > 0 && (
                <span className="w-5 h-5 bg-stone-900 text-white rounded-full text-[10px] flex items-center justify-center font-bold">
                  {myOrders.length}
                </span>
              )}
            </button>
          </div>
        </div>

        {/* Current User Active Package Banner */}
        {isUserSubscribed && (
          <div className="bg-gradient-to-r from-stone-900 to-stone-800 rounded-2xl p-6 text-white shadow-lg flex flex-col md:flex-row items-center justify-between gap-6">
            <div className="space-y-1 text-center md:text-left">
              <div className="inline-flex items-center gap-2 px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 text-xs font-semibold">
                <CheckCircle2 className="w-3.5 h-3.5" />
                Active Package Membership
              </div>
              <h3 className="text-xl font-bold">
                {user?.package_plan === 'plan_b' ? 'Plan B: Advance Purchase Package' : 'Plan A: Instant Purchase Package'} (₹{user?.package_tier?.toLocaleString('en-IN')})
              </h3>
              <div className="flex flex-wrap gap-3 text-xs text-stone-300 pt-1">
                <span>
                  Cash Product Wallet: <strong className="text-emerald-400">₹{(user?.cash_purchase_wallet_balance || 0).toLocaleString('en-IN')}</strong> (100% Shop Redeem)
                </span>
                <span className="text-stone-500">•</span>
                <span>
                  Discount Wallet: <strong className="text-amber-400">₹{(user?.purchase_wallet_balance || 0).toLocaleString('en-IN')}</strong> (50% Max Off)
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs">
              <div className="bg-white/10 rounded-xl p-3 text-center min-w-[120px]">
                <p className="text-stone-400">Cumulative Income</p>
                <p className="text-lg font-bold text-white">₹{(user?.package_earnings_total || 0).toLocaleString('en-IN')}</p>
                <p className="text-[10px] text-stone-400">
                  Cap: ₹{user?.package_plan === 'plan_b' ? '10,000' : '9,000 (3X)'}
                </p>
              </div>

              <div className="bg-white/10 rounded-xl p-3 text-center min-w-[120px]">
                <p className="text-stone-400">Binary Pairs Matched</p>
                <p className="text-lg font-bold text-amber-400">{user?.package_matched_pairs || 0}</p>
                <p className="text-[10px] text-stone-400">
                  Left: {user?.package_left_count || 0} | Right: {user?.package_right_count || 0}
                </p>
              </div>

              {user?.package_status === 'capped' && (
                <div className="bg-rose-500/20 border border-rose-500/30 text-rose-300 p-3 rounded-xl text-center">
                  <p className="font-bold">Cap Reached!</p>
                  <p className="text-[10px]">Re-topup ID to continue earning binary & royalty.</p>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Success Modal / Banner */}
        {successOrder && (
          <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-6 text-center space-y-4">
            <div className="w-12 h-12 bg-emerald-100 text-emerald-600 rounded-full flex items-center justify-center mx-auto">
              <CheckCircle2 className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-emerald-900">Subscription Submitted Successfully!</h3>
              <p className="text-xs text-emerald-700 max-w-md mx-auto mt-1">
                Your order #{successOrder.id} for {successOrder.plan_type.toUpperCase().replace('_', ' ')} (₹{successOrder.tier_amount}) has been recorded.
                Once verified by Admin, your purchase wallet will be credited and binary matching will be activated.
              </p>
            </div>
            <div className="flex justify-center gap-3">
              <button
                onClick={() => setSuccessOrder(null)}
                className="px-4 py-2 bg-emerald-600 text-white rounded-xl text-xs font-bold hover:bg-emerald-700 transition"
              >
                Done
              </button>
              <button
                onClick={() => { setSuccessOrder(null); setActiveTab('history'); }}
                className="px-4 py-2 bg-white border border-emerald-300 text-emerald-800 rounded-xl text-xs font-bold hover:bg-emerald-50 transition"
              >
                View Status
              </button>
            </div>
          </div>
        )}

        {/* Current User Active Online Franchise Banner */}
        {hasFranchise && (
          <div className="bg-gradient-to-r from-indigo-950 to-slate-900 rounded-2xl p-6 text-white shadow-lg flex flex-col md:flex-row items-center justify-between gap-6 border border-indigo-500/30">
            <div className="space-y-1 text-center md:text-left">
              <div className="inline-flex items-center gap-2 px-2.5 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 text-xs font-semibold">
                <Award className="w-3.5 h-3.5" />
                Online Franchise Partner
              </div>
              <h3 className="text-xl font-bold">
                ₹{(user?.franchise_tier || 0).toLocaleString('en-IN')} Online Franchise
              </h3>
              <p className="text-xs text-slate-300">
                5% Binary SW Points + 5% Direct Referral Commission + Combined 200% Cap
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs">
              <div className="bg-white/10 rounded-xl p-3 text-center min-w-[150px]">
                <p className="text-slate-300">Combined Income Earned</p>
                <p className="text-lg font-bold text-emerald-400">
                  ₹{(user?.franchise_earnings_total || 0).toLocaleString('en-IN')}
                </p>
                <p className="text-[10px] text-slate-300">
                  200% Cap: ₹{(user?.franchise_cap_limit || ((user?.franchise_tier || 0) * 2)).toLocaleString('en-IN')}
                </p>
              </div>

              {user?.franchise_status === 'capped' && (
                <div className="bg-rose-500/20 border border-rose-500/30 text-rose-300 p-3 rounded-xl text-center">
                  <p className="font-bold">200% Cap Reached!</p>
                  <p className="text-[10px]">Re-topup Online Franchise to continue earning.</p>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Tab 1: Plans Comparison (Plan B hidden temporarily; Plan A + Online Franchise Tiers) */}
        {activeTab === 'plans' && (
          <div className="space-y-10">
            {/* Section 1: Plan A (₹3,000 Starter Package) */}
            <div className="max-w-3xl mx-auto">
              <div className="bg-white rounded-3xl border-2 border-amber-300 p-6 sm:p-8 flex flex-col justify-between hover:border-amber-500 hover:shadow-xl transition-all relative overflow-hidden group shadow-md">
                <div className="space-y-6">
                  {/* Badge */}
                  <div className="flex items-center justify-between">
                    <span className="px-3 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-800">
                      PLAN A • INSTANT PURCHASE
                    </span>
                    {packageSwConfig.plan_a_sw > 0 ? (
                      <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-sky-100 text-sky-800">
                        +{packageSwConfig.plan_a_sw} SW Points
                      </span>
                    ) : (
                      <span className="text-xs text-stone-500 font-medium">Standard Starter Tier</span>
                    )}
                  </div>

                  <div>
                    <h3 className="text-2xl font-black text-[#251117]">Instant Product Package</h3>
                    <p className="text-xs text-stone-500 mt-1">
                      Get ₹3,000 Product Cash Wallet + ₹1,500 separate Discount Wallet immediately upon approval.
                    </p>
                  </div>

                  {/* Pricing Display */}
                  <div className="bg-[#FAF7F2] p-5 rounded-2xl flex items-baseline justify-between">
                    <div>
                      <span className="text-4xl font-extrabold text-[#251117]">₹3,000</span>
                      <span className="text-xs text-stone-500 block">One-time Joining Cost</span>
                    </div>
                    <div className="text-right">
                      <span className="text-sm font-bold text-amber-600 block">₹3,000 Cash + ₹1,500 Discount</span>
                      <span className="text-[10px] text-stone-500">Two Separate Wallets Credited</span>
                    </div>
                  </div>

                  {/* Feature Breakdown */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 text-xs text-stone-700">
                    <div className="flex items-start gap-2.5">
                      <ShoppingBag className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Product Cash Wallet (₹3,000):</strong> 100% redeemable on shop orders anytime (pay only extra difference above ₹3,000).
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Wallet className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Separate Discount Wallet (₹1,500):</strong> Redeem up to 50% off per separate store order.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <TrendingUp className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Binary Matching:</strong> ₹300 per pair (2:1 or 1:2 first pair, then 1:1). Daily ceiling: ₹5,000/day.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Gift className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Direct Referral Cashback (15 Mo):</strong> 4 directs → ₹200/mo • 5 directs → ₹400/mo.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Layers className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Sponsor Royalty:</strong> 4% Direct + 1% across 3 indirect levels (7% total).
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Clock className="w-4 h-4 text-purple-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">3X Re-topup Cap:</strong> Re-topup at ₹9,000 (3 × ₹3,000) cumulative earnings.
                      </div>
                    </div>
                  </div>
                </div>

                <div className="pt-6">
                  <button
                    onClick={() => {
                      setSelectedPlan('plan_a');
                      setError('');
                    }}
                    className="w-full py-3.5 px-4 rounded-xl bg-amber-600 text-white font-bold text-sm hover:bg-amber-700 transition-all flex items-center justify-center gap-2 shadow-md cursor-pointer"
                  >
                    Select Plan A (₹3,000)
                    <ArrowRight className="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>

            {/* Section 2: Online Franchise Packages (₹25,000, ₹50,000, ₹1,00,000) */}
            <div className="space-y-5">
              <div className="text-center space-y-1.5">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-100 text-indigo-800 text-xs font-bold uppercase tracking-wider">
                  <Award className="w-3.5 h-3.5" />
                  Online Franchise Partner Packages
                </span>
                <h2 className="text-2xl sm:text-3xl font-black text-[#251117]">
                  Become an Online Franchise Partner
                </h2>
                <p className="text-xs sm:text-sm text-stone-600 max-w-2xl mx-auto">
                  High-tier franchise packages with <strong>5% Binary Volume</strong>, <strong>5% Direct Referral Commission</strong> to the referrer, and a <strong>200% Combined Re-topup Cap</strong>.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                {[
                  {
                    id: 'franchise_25k' as SelectedPlanType,
                    badge: 'SILVER FRANCHISE',
                    title: '₹25,000 Franchise',
                    amount: 25000,
                    sw: packageSwConfig.franchise_25k_sw,
                    directBonus: 1250,
                    cap: 50000,
                    accent: 'border-slate-300 hover:border-indigo-400',
                    btn: 'bg-slate-900 hover:bg-indigo-700',
                  },
                  {
                    id: 'franchise_50k' as SelectedPlanType,
                    badge: 'GOLD FRANCHISE',
                    title: '₹50,000 Franchise',
                    amount: 50000,
                    sw: packageSwConfig.franchise_50k_sw,
                    directBonus: 2500,
                    cap: 100000,
                    accent: 'border-amber-300 hover:border-amber-500 shadow-lg',
                    btn: 'bg-amber-600 hover:bg-amber-700',
                  },
                  {
                    id: 'franchise_100k' as SelectedPlanType,
                    badge: 'DIAMOND FRANCHISE',
                    title: '₹1,00,000 Franchise',
                    amount: 100000,
                    sw: packageSwConfig.franchise_100k_sw,
                    directBonus: 5000,
                    cap: 200000,
                    accent: 'border-indigo-400 hover:border-indigo-600 shadow-xl',
                    btn: 'bg-indigo-600 hover:bg-indigo-700',
                  },
                ].map((tier) => (
                  <div
                    key={tier.id}
                    className={`bg-white rounded-3xl border-2 p-6 flex flex-col justify-between transition-all ${tier.accent}`}
                  >
                    <div className="space-y-4">
                      <div className="flex items-center justify-between gap-2">
                        <span className="px-2.5 py-1 rounded-full text-[10px] font-black bg-indigo-100 text-indigo-800 tracking-wider">
                          {tier.badge}
                        </span>
                        <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-sky-100 text-sky-800">
                          {tier.sw} SW (5% Binary)
                        </span>
                      </div>

                      <div>
                        <h3 className="text-xl font-black text-[#251117]">{tier.title}</h3>
                        <p className="text-3xl font-black text-indigo-700 mt-1">
                          ₹{tier.amount.toLocaleString('en-IN')}
                        </p>
                      </div>

                      <div className="space-y-2.5 text-xs text-stone-700 pt-2 border-t border-stone-100">
                        <div className="flex items-start gap-2">
                          <Zap className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
                          <span>
                            <strong>5% Binary Volume:</strong> Distributes <strong>{tier.sw} SW</strong> up your team binary tree.
                          </span>
                        </div>
                        <div className="flex items-start gap-2">
                          <Gift className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                          <span>
                            <strong>5% Direct Referral:</strong> Referrer earns <strong>₹{tier.directBonus.toLocaleString('en-IN')}</strong> directly.
                          </span>
                        </div>
                        {packageSwConfig.franchise_monthly_roi_pct > 0 && (
                          <div className="flex items-start gap-2">
                            <TrendingUp className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                            <span>
                              <strong>Monthly Return:</strong> {packageSwConfig.franchise_monthly_roi_pct}%/mo ({packageSwConfig.franchise_roi_months} mo).
                            </span>
                          </div>
                        )}
                        <div className="flex items-start gap-2">
                          <Clock className="w-4 h-4 text-purple-600 shrink-0 mt-0.5" />
                          <span>
                            <strong>200% Re-topup Cap:</strong> Re-topup when combined ROI + Binary + Referral income reaches <strong>₹{tier.cap.toLocaleString('en-IN')}</strong>.
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="pt-5">
                      <button
                        onClick={() => {
                          setSelectedPlan(tier.id);
                          setError('');
                        }}
                        className={`w-full py-3 px-4 rounded-xl text-white font-bold text-xs transition-all flex items-center justify-center gap-2 shadow cursor-pointer ${tier.btn}`}
                      >
                        Select ₹{tier.amount.toLocaleString('en-IN')} Franchise
                        <ArrowRight className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Tab 2: My Subscriptions & Cashbacks */}
        {activeTab === 'history' && (
          <div className="space-y-6">
            {loadingData ? (
              <div className="bg-white rounded-2xl p-12 text-center text-stone-500 space-y-3">
                <RefreshCw className="w-8 h-8 animate-spin mx-auto text-amber-600" />
                <p className="text-xs">Loading package history & cashback progress...</p>
              </div>
            ) : (
              <>
                {/* 15-Month Cashbacks Section */}
                <div className="bg-white rounded-2xl p-6 border border-stone-200 shadow-sm space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-lg font-bold text-[#251117] flex items-center gap-2">
                        <Gift className="w-5 h-5 text-rose-500" />
                        15-Month Direct Referral Cashbacks
                      </h3>
                      <p className="text-xs text-stone-500">
                        Monthly reward schedules earned through your direct referrals.
                      </p>
                    </div>
                    {myCashbacks.length > 0 && (
                      <span className="px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-800 text-xs font-bold">
                        {myCashbacks.length} Active Schedule
                      </span>
                    )}
                  </div>

                  {myCashbacks.length === 0 ? (
                    <div className="bg-[#FAF7F2] p-8 rounded-xl text-center space-y-2 text-stone-500">
                      <p className="text-sm font-semibold">No Active Cashback Schedule Yet</p>
                      <p className="text-xs max-w-md mx-auto">
                        Refer 4 direct members on Plan A (or 3 on Plan B) to unlock ₹200/month for 15 months.
                        Refer 5 direct members on Plan A (or 4 on Plan B) to upgrade to ₹400/month for 15 months!
                      </p>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      {myCashbacks.map((cb) => (
                        <div key={cb.id} className="border border-stone-200 rounded-xl p-5 space-y-3 bg-[#FAF7F2]">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold uppercase tracking-wider text-amber-700">
                              {cb.reward_target === 'product_wallet'
                                ? `${cb.plan_type.toUpperCase().replace(/_/g, ' ')} • MONTHLY PRODUCT WALLET`
                                : cb.reward_target === 'franchise_roi'
                                ? `${cb.plan_type.toUpperCase().replace(/_/g, ' ')} • FRANCHISE MONTHLY RETURN`
                                : `${cb.plan_type.toUpperCase().replace(/_/g, ' ')} • REFERRAL CASHBACK`}
                            </span>
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              cb.status === 'completed' ? 'bg-stone-200 text-stone-800' : 'bg-emerald-100 text-emerald-800'
                            }`}>
                              {cb.status.toUpperCase()}
                            </span>
                          </div>

                          <div className="flex items-baseline justify-between">
                            <span className="text-2xl font-black text-[#251117]">₹{cb.monthly_amount.toLocaleString('en-IN')}<span className="text-xs font-normal text-stone-500"> / month</span></span>
                            <span className="text-xs text-stone-500 font-medium">
                              {cb.reward_target === 'product_wallet'
                                ? 'Product Cash Wallet Credit'
                                : cb.reward_target === 'franchise_roi'
                                ? 'Toward 200% Combined Cap'
                                : <>Direct Referrals: <strong>{cb.direct_referrals_count}</strong></>}
                            </span>
                          </div>

                          {/* Progress Bar */}
                          <div>
                            <div className="flex justify-between text-xs text-stone-600 mb-1">
                              <span>Disbursed: Month {cb.months_paid} of {cb.total_months}</span>
                              <span className="font-bold">₹{(cb.months_paid * cb.monthly_amount).toLocaleString('en-IN')} / ₹{(cb.total_months * cb.monthly_amount).toLocaleString('en-IN')}</span>
                            </div>
                            <div className="w-full bg-stone-200 rounded-full h-2 overflow-hidden">
                              <div
                                className="bg-emerald-500 h-2 rounded-full transition-all"
                                style={{ width: `${(cb.months_paid / cb.total_months) * 100}%` }}
                              />
                            </div>
                          </div>

                          {cb.next_payout_at && (
                            <p className="text-[11px] text-stone-500 flex items-center gap-1.5 pt-1">
                              <Clock className="w-3.5 h-3.5 text-amber-600" />
                              Next payout scheduled: {new Date(cb.next_payout_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Subscriptions Order History */}
                <div className="bg-white rounded-2xl p-6 border border-stone-200 shadow-sm space-y-4">
                  <h3 className="text-lg font-bold text-[#251117] flex items-center gap-2">
                    <Clock className="w-5 h-5 text-stone-600" />
                    Subscription Orders History
                  </h3>

                  {myOrders.length === 0 ? (
                    <div className="bg-[#FAF7F2] p-8 rounded-xl text-center text-stone-500 text-xs">
                      You haven't submitted any package subscription orders yet. Select a plan above to get started!
                    </div>
                  ) : (
                    <div className="divide-y divide-stone-100">
                      {myOrders.map((order) => (
                        <div key={order.id} className="py-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="font-bold text-stone-900 text-sm">
                                {order.plan_type.toUpperCase().replace('_', ' ')} (₹{order.tier_amount.toLocaleString('en-IN')})
                              </span>
                              <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                order.status === 'approved'
                                  ? 'bg-emerald-100 text-emerald-800'
                                  : order.status === 'rejected'
                                  ? 'bg-rose-100 text-rose-800'
                                  : 'bg-amber-100 text-amber-800'
                              }`}>
                                {order.status.toUpperCase()}
                              </span>
                            </div>
                            <p className="text-stone-500 mt-0.5">
                              Order #{order.id} • {new Date(order.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })}
                            </p>
                            {order.upi_trans_id && (
                              <p className="text-stone-600 font-mono text-[11px] mt-0.5">
                                UTR: {order.upi_trans_id}
                              </p>
                            )}
                          </div>

                          <div className="text-left sm:text-right">
                            {order.status === 'approved' ? (
                              <div className="space-y-0.5">
                                {order.cash_wallet_credited > 0 && (
                                  <p className="text-emerald-700 font-bold">
                                    Cash Product Wallet: +₹{order.cash_wallet_credited.toLocaleString('en-IN')}
                                  </p>
                                )}
                                <p className="text-amber-700 font-bold">
                                  Discount Wallet: +₹{order.purchase_wallet_credited.toLocaleString('en-IN')}
                                </p>
                                {(order.sw_credited || 0) > 0 && (
                                  <p className="text-sky-700 font-bold">
                                    SW Points Credited: +{order.sw_credited} SW
                                  </p>
                                )}
                              </div>
                            ) : order.status === 'pending' ? (
                              <p className="text-amber-700">Verification in progress by Admin</p>
                            ) : (
                              <p className="text-rose-700">{order.admin_notes || 'Subscription rejected'}</p>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {/* Modal: Subscription Checkout */}
        {selectedPlan && (
          <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
            <div className="bg-white rounded-3xl max-w-lg w-full p-6 sm:p-8 space-y-6 shadow-2xl relative my-8">

              {/* Close Button */}
              <button
                onClick={() => { setSelectedPlan(null); setError(''); }}
                className="absolute top-5 right-5 text-stone-400 hover:text-stone-700 p-1.5 rounded-full hover:bg-stone-100 transition"
              >
                ✕
              </button>

              <div className="space-y-1">
                <span className="px-3 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-800">
                  {selectedPlan.toUpperCase().replace(/_/g, ' ')}
                </span>
                <h3 className="text-2xl font-black text-[#251117]">
                  Subscribe to {PLAN_LABEL_MAP[selectedPlan]}
                </h3>
                <p className="text-xs text-stone-500">
                  Amount Payable:{' '}
                  <strong className="text-stone-900 font-bold text-sm">
                    ₹{(PLAN_AMOUNT_MAP[selectedPlan] || 3000).toLocaleString('en-IN')}.00
                  </strong>{' '}
                  •{' '}
                  {selectedPlan === 'plan_a'
                    ? <>Credits <strong className="text-emerald-700 font-bold">₹3,000 Product Wallet</strong> + <strong className="text-amber-700 font-bold">₹1,500 Discount Wallet</strong></>
                    : <>5% Binary SW + 5% Direct Referral + 200% Re-topup Cap</>}
                </p>
              </div>

              {error && (
                <div className="bg-rose-50 border border-rose-200 text-rose-700 px-4 py-3 rounded-xl text-xs flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-500" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubscribe} className="space-y-5">

                {/* 1. Primary Direct GPay / UPI App Launch + QR */}
                <div className="bg-[#FAF7F2] p-4 rounded-2xl border border-stone-200 space-y-3">
                  <a
                    href={getUpiDeepLink(selectedPlan, PLAN_AMOUNT_MAP[selectedPlan] || 3000)}
                    className="w-full py-3 px-4 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs sm:text-sm font-black flex items-center justify-center gap-2 transition shadow-md shadow-emerald-600/20"
                  >
                    <Smartphone className="w-4 h-4" />
                    Pay ₹{(PLAN_AMOUNT_MAP[selectedPlan] || 3000).toLocaleString('en-IN')} Directly via Google Pay / UPI App
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>

                  <div className="flex items-center gap-4 pt-1">
                    <img
                      src={paymentQrImage}
                      alt="UPI Payment QR"
                      className="w-24 h-24 object-contain rounded-xl border border-stone-300 bg-white p-1"
                    />
                    <div className="space-y-1 text-xs">
                      <p className="font-bold text-stone-800">Or Scan Official UPI QR</p>
                      <p className="text-[11px] text-stone-500">Merchant: {merchantUpiName} ({merchantUpiId})</p>
                      <p className="text-[10.5px] text-stone-600">
                        After paying in Google Pay / PhonePe, enter your 12-digit UTR or upload the payment screenshot below.
                      </p>
                    </div>
                  </div>
                </div>

                {/* 2. Payment Proof / UTR */}
                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-bold text-stone-800 mb-1">
                      12-Digit UPI Transaction ID / UTR <span className="text-rose-500">*</span>
                    </label>
                    <input
                      type="text"
                      placeholder="e.g. 429384729182"
                      value={upiTransId}
                      onChange={(e) => setUpiTransId(e.target.value)}
                      className="w-full px-3 py-2.5 rounded-xl border border-stone-300 text-xs focus:ring-2 focus:ring-amber-500 focus:outline-none"
                    />
                    <p className="text-[10px] text-stone-400 mt-1">Found in your payment receipt from GPay, PhonePe, Paytm, etc.</p>
                  </div>

                  <div>
                    <label className="block text-xs font-bold text-stone-800 mb-1">
                      Payment Screenshot / Proof (Optional)
                    </label>
                    <input
                      type="file"
                      accept="image/*"
                      onChange={handleProofUpload}
                      disabled={uploadingProof}
                      className="w-full text-xs text-stone-500 file:mr-3 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-bold file:bg-stone-100 file:text-stone-700 hover:file:bg-stone-200 cursor-pointer"
                    />
                    {uploadingProof && <p className="text-[10px] text-amber-600 mt-1">Uploading image...</p>}
                    {paymentProofUrl && <p className="text-[10px] text-emerald-600 mt-1">✓ Proof screenshot attached</p>}
                  </div>
                </div>

                {/* Info note explaining flexible product selection after approval */}
                <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-3.5 text-[11px] text-emerald-800 leading-relaxed">
                  <strong>No need to pick products now!</strong> Once approved by Admin, your wallet credits are unlocked immediately. You can browse the Shop anytime, pick products you want (even above ₹3,000 by paying only the balance), and enter your delivery address at checkout.
                </div>

                {/* Submit Button */}
                <div className="pt-2 flex gap-3">
                  <button
                    type="button"
                    onClick={() => { setSelectedPlan(null); setError(''); }}
                    className="flex-1 py-3 px-4 rounded-xl border border-stone-300 text-stone-700 font-bold text-xs hover:bg-stone-50 transition"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submitting || uploadingProof}
                    className="flex-1 py-3 px-4 rounded-xl bg-amber-600 text-white font-bold text-xs hover:bg-amber-700 transition flex items-center justify-center gap-2 shadow-md shadow-amber-600/20 disabled:opacity-50"
                  >
                    {submitting ? (
                      <>
                        <RefreshCw className="w-4 h-4 animate-spin" />
                        Submitting...
                      </>
                    ) : (
                      'Confirm & Submit'
                    )}
                  </button>
                </div>

              </form>
            </div>
          </div>
        )}

      </div>
    </div>
  );
};
