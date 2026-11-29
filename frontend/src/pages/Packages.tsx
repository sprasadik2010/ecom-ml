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
  QrCode,
  Copy,
  Check,
  ExternalLink,
  Smartphone,
  AlertCircle,
  HelpCircle,
  Sparkles,
  TrendingUp,
  RefreshCw,
  ShoppingBag,
  Layers,
  ChevronRight,
  Wallet
} from 'lucide-react';
import confetti from 'canvas-confetti';
import paymentQrImage from '../assets/payment_qr.jpg';

export const Packages: React.FC = () => {
  const { user, token, refreshUser } = useAuth();
  const navigate = useNavigate();

  // Tab: 'plans' | 'history'
  const [activeTab, setActiveTab] = useState<'plans' | 'history'>('plans');

  // Selected plan for checkout: 'plan_a' | 'plan_b' | null
  const [selectedPlan, setSelectedPlan] = useState<'plan_a' | 'plan_b' | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successOrder, setSuccessOrder] = useState<PackageOrder | null>(null);

  // User package data
  const [myOrders, setMyOrders] = useState<PackageOrder[]>([]);
  const [myCashbacks, setMyCashbacks] = useState<MonthlyCashback[]>([]);
  const [loadingData, setLoadingData] = useState(false);

  // Form inputs for subscription
  const [shippingName, setShippingName] = useState(user?.full_name || '');
  const [shippingAddress, setShippingAddress] = useState('');
  const [shippingCity, setShippingCity] = useState('');
  const [shippingState, setShippingState] = useState('');
  const [shippingZip, setShippingZip] = useState('');
  const [shippingPhone, setShippingPhone] = useState(user?.phone_number || '');
  const [upiTransId, setUpiTransId] = useState('');
  const [upiPayerVpa, setUpiPayerVpa] = useState('');
  const [paymentProofUrl, setPaymentProofUrl] = useState('');
  const [copiedUpi, setCopiedUpi] = useState(false);
  const [uploadingProof, setUploadingProof] = useState(false);

  const merchantUpiId = 'sharathponnammu@oksbi';
  const merchantUpiName = 'sharath kumar';

  // Sync user details
  useEffect(() => {
    if (user?.full_name && !shippingName) setShippingName(user.full_name);
    if (user?.phone_number && !shippingPhone) setShippingPhone(user.phone_number);
  }, [user]);

  // Fetch user package orders & cashbacks
  const fetchPackageData = async () => {
    if (!token) return;
    setLoadingData(true);
    try {
      const [ordersRes, cashbacksRes] = await Promise.all([
        fetch(`${API_BASE_URL}/packages/my-orders`, {
          headers: { Authorization: `Bearer ${token}` }
        }),
        fetch(`${API_BASE_URL}/packages/my-cashbacks`, {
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
    } catch (err) {
      console.warn('Could not fetch package orders:', err);
    } finally {
      setLoadingData(false);
    }
  };

  useEffect(() => {
    fetchPackageData();
  }, [token]);

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedUpi(true);
    setTimeout(() => setCopiedUpi(false), 2500);
  };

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
      const res = await fetch(`${API_BASE_URL}/admin/upload`, {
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

    if (!shippingName.trim() || !shippingAddress.trim() || !shippingPhone.trim()) {
      setError('Please provide complete shipping and contact details.');
      return;
    }

    if (!upiTransId.trim() && !paymentProofUrl) {
      setError('Please provide your 12-digit UPI Reference / UTR Number or upload payment proof screenshot.');
      return;
    }

    setSubmitting(true);
    setError('');

    try {
      const payload = {
        plan_type: selectedPlan,
        tier_amount: 3000.0,
        payment_method: 'upi_qr',
        upi_trans_id: upiTransId.trim() || undefined,
        upi_payer_vpa: upiPayerVpa.trim() || undefined,
        payment_proof_url: paymentProofUrl || undefined,
        shipping_name: shippingName.trim(),
        shipping_address: shippingAddress.trim(),
        shipping_city: shippingCity.trim(),
        shipping_state: shippingState.trim(),
        shipping_zip: shippingZip.trim(),
        shipping_phone: shippingPhone.trim()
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

  return (
    <div className="min-h-screen bg-[#FAF7F2] py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-6xl mx-auto space-y-8">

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
              <p className="text-xs text-stone-300">
                Purchase Wallet Balance: <span className="font-bold text-amber-400">₹{(user?.purchase_wallet_balance || 0).toLocaleString('en-IN')}</span> (use up to 50% on shop orders)
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs">
              <div className="bg-white/10 rounded-xl p-3 text-center min-w-[120px]">
                <p className="text-stone-400">Cumulative Income</p>
                <p className="text-lg font-bold text-white">₹{(user?.package_earnings_total || 0).toLocaleString('en-IN')}</p>
                <p className="text-[10px] text-stone-400">
                  Cap: ₹{user?.package_plan === 'plan_b' ? '10,000' : '6,000 (2X)'}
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

        {/* Tab 1: Plans Comparison */}
        {activeTab === 'plans' && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-8">

              {/* PLAN A */}
              <div className="bg-white rounded-3xl border-2 border-stone-200 p-6 sm:p-8 flex flex-col justify-between hover:border-amber-400 hover:shadow-xl transition-all relative overflow-hidden group">
                <div className="space-y-6">
                  {/* Badge */}
                  <div className="flex items-center justify-between">
                    <span className="px-3 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-800">
                      PLAN A • INSTANT PURCHASE
                    </span>
                    <span className="text-xs text-stone-500 font-medium">Standard Tier</span>
                  </div>

                  <div>
                    <h3 className="text-2xl font-black text-[#251117]">Instant Product Package</h3>
                    <p className="text-xs text-stone-500 mt-1">
                      Receive complete products immediately and unlock instant 50% shopping wallet credit.
                    </p>
                  </div>

                  {/* Pricing Display */}
                  <div className="bg-[#FAF7F2] p-5 rounded-2xl flex items-baseline justify-between">
                    <div>
                      <span className="text-4xl font-extrabold text-[#251117]">₹3,000</span>
                      <span className="text-xs text-stone-500 block">One-time Joining Cost</span>
                    </div>
                    <div className="text-right">
                      <span className="text-sm font-bold text-amber-600 block">+ ₹1,500</span>
                      <span className="text-[10px] text-stone-500">Shopping Wallet (50%)</span>
                    </div>
                  </div>

                  {/* Feature Breakdown */}
                  <div className="space-y-3 text-xs text-stone-700">
                    <div className="flex items-start gap-2.5">
                      <ShoppingBag className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Products Received:</strong> ₹3,000 worth of premium products delivered immediately.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Wallet className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Shopping Wallet:</strong> ₹1,500 credited to account. Redeem up to 50% on future store orders.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <TrendingUp className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Binary Matching:</strong> ₹300 per pair. First pair 2:1 or 1:2, subsequent pairs 1:1.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <ShieldCheck className="w-4 h-4 text-stone-700 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Daily Ceiling:</strong> ₹5,000 per day matching cap.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Gift className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Direct Referral Cashback (15 Months):</strong>
                        <ul className="list-disc list-inside mt-1 space-y-0.5 text-stone-600">
                          <li>4 Direct Referrals → <strong>₹200/month</strong> for 15 mo (₹3,000 total)</li>
                          <li>5 Direct Referrals → <strong>₹400/month</strong> for 15 mo (₹6,000 total)</li>
                        </ul>
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Layers className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Sponsor Royalty:</strong> 4% Direct Sponsor + 1% across 3 indirect levels (7% total).
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Clock className="w-4 h-4 text-purple-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">2X Re-topup Cap:</strong> Re-topup required when total cumulative income reaches ₹6,000.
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
                    className="w-full py-3.5 px-4 rounded-xl bg-stone-900 text-white font-bold text-sm hover:bg-black transition-all flex items-center justify-center gap-2 shadow-md group-hover:bg-amber-600"
                  >
                    Select Plan A (₹3,000)
                    <ArrowRight className="w-4 h-4" />
                  </button>
                </div>
              </div>

              {/* PLAN B */}
              <div className="bg-white rounded-3xl border-2 border-emerald-400 p-6 sm:p-8 flex flex-col justify-between hover:border-emerald-500 hover:shadow-2xl transition-all relative overflow-hidden group shadow-lg">
                {/* Popular Badge */}
                <div className="absolute top-0 right-0 bg-emerald-600 text-white text-[10px] font-black uppercase tracking-wider py-1.5 px-4 rounded-bl-2xl">
                  ★ Maximum Returns & 100% Wallet
                </div>

                <div className="space-y-6">
                  {/* Badge */}
                  <div className="flex items-center justify-between">
                    <span className="px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800">
                      PLAN B • ADVANCE PURCHASE
                    </span>
                  </div>

                  <div>
                    <h3 className="text-2xl font-black text-[#251117]">Advance Purchase Package</h3>
                    <p className="text-xs text-stone-500 mt-1">
                      100% shopping wallet credit upfront + monthly product shipments + higher ₹400 binary match.
                    </p>
                  </div>

                  {/* Pricing Display */}
                  <div className="bg-emerald-50/60 p-5 rounded-2xl flex items-baseline justify-between border border-emerald-100">
                    <div>
                      <span className="text-4xl font-extrabold text-[#251117]">₹3,000</span>
                      <span className="text-xs text-stone-500 block">One-time Joining Cost</span>
                    </div>
                    <div className="text-right">
                      <span className="text-sm font-bold text-emerald-700 block">+ ₹3,000</span>
                      <span className="text-[10px] text-stone-500">Shopping Wallet (100%)</span>
                    </div>
                  </div>

                  {/* Feature Breakdown */}
                  <div className="space-y-3 text-xs text-stone-700">
                    <div className="flex items-start gap-2.5">
                      <ShoppingBag className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Products Received:</strong> ₹500 product delivered monthly for 6 months (₹3,000 total).
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Wallet className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Shopping Wallet:</strong> ₹3,000 (100%) credited upfront! Redeem up to 50% on future store orders.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <TrendingUp className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Higher Binary Matching:</strong> ₹400 per pair (₹100 higher than Plan A!). First pair 2:1 or 1:2, then 1:1.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <ShieldCheck className="w-4 h-4 text-stone-700 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Daily Ceiling:</strong> ₹5,000 per day matching cap.
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Gift className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Faster Cashback Qualification:</strong>
                        <ul className="list-disc list-inside mt-1 space-y-0.5 text-stone-600">
                          <li>Only 3 Direct Referrals → <strong>₹200/month</strong> for 15 mo (₹3,000 total)</li>
                          <li>Only 4 Direct Referrals → <strong>₹400/month</strong> for 15 mo (₹6,000 total)</li>
                        </ul>
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Layers className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Sponsor Royalty:</strong> 4% Direct Sponsor + 1% across 3 indirect levels (7% total).
                      </div>
                    </div>

                    <div className="flex items-start gap-2.5">
                      <Clock className="w-4 h-4 text-purple-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="text-stone-900">Higher Income Cap:</strong> ₹10,000 total cumulative cap before re-topup.
                      </div>
                    </div>
                  </div>
                </div>

                <div className="pt-6">
                  <button
                    onClick={() => {
                      setSelectedPlan('plan_b');
                      setError('');
                    }}
                    className="w-full py-3.5 px-4 rounded-xl bg-emerald-600 text-white font-bold text-sm hover:bg-emerald-700 transition-all flex items-center justify-center gap-2 shadow-lg shadow-emerald-600/20"
                  >
                    Select Plan B (₹3,000)
                    <ArrowRight className="w-4 h-4" />
                  </button>
                </div>
              </div>

            </div>

            {/* Scale-up Notice */}
            <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 text-center text-xs text-amber-800">
              💡 <strong>Upcoming Higher Tiers:</strong> ₹5,000 and ₹10,000 tiers will be unlocked following the same binary & cashback structure. Current active tier: ₹3,000.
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
                              {cb.plan_type.toUpperCase().replace('_', ' ')} REWARDS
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
                              Direct Referrals: <strong>{cb.direct_referrals_count}</strong>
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
                              <p className="text-emerald-700 font-bold">
                                Wallet Credited: ₹{order.purchase_wallet_credited.toLocaleString('en-IN')}
                              </p>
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
                  {selectedPlan.toUpperCase().replace('_', ' ')}
                </span>
                <h3 className="text-2xl font-black text-[#251117]">Subscribe to {selectedPlan === 'plan_a' ? 'Plan A' : 'Plan B'}</h3>
                <p className="text-xs text-stone-500">
                  Amount: <strong className="text-stone-900 font-bold text-sm">₹3,000.00</strong> • Instant Shopping Wallet: <strong className="text-emerald-700 font-bold">{selectedPlan === 'plan_a' ? '₹1,500' : '₹3,000'}</strong>
                </p>
              </div>

              {error && (
                <div className="bg-rose-50 border border-rose-200 text-rose-700 px-4 py-3 rounded-xl text-xs flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-500" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubscribe} className="space-y-5">

                {/* 1. Payment QR & Deep Link */}
                <div className="bg-[#FAF7F2] p-4 rounded-2xl border border-stone-200 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-stone-900 flex items-center gap-1.5">
                      <QrCode className="w-4 h-4 text-amber-600" />
                      Scan or Pay via UPI
                    </span>
                    <a
                      href={getUpiDeepLink(selectedPlan, 3000)}
                      className="inline-flex items-center gap-1 px-3 py-1 bg-stone-900 text-white rounded-lg text-xs font-bold hover:bg-black transition"
                    >
                      <Smartphone className="w-3.5 h-3.5" />
                      Pay via UPI App
                    </a>
                  </div>

                  <div className="flex items-center gap-4">
                    <img
                      src={paymentQrImage}
                      alt="UPI Payment QR"
                      className="w-24 h-24 object-contain rounded-xl border border-stone-300 bg-white p-1"
                    />
                    <div className="space-y-1 text-xs">
                      <p className="text-stone-500">Pay to Merchant UPI ID:</p>
                      <div className="flex items-center gap-1.5 font-mono font-bold text-stone-800">
                        <span>{merchantUpiId}</span>
                        <button
                          type="button"
                          onClick={() => copyToClipboard(merchantUpiId)}
                          className="p-1 hover:bg-stone-200 rounded text-stone-600 transition"
                          title="Copy UPI ID"
                        >
                          {copiedUpi ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                        </button>
                      </div>
                      <p className="text-[11px] text-stone-500">Merchant: {merchantUpiName}</p>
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

                {/* 3. Shipping Details */}
                <div className="space-y-3 border-t border-stone-200 pt-4">
                  <h4 className="text-xs font-bold text-stone-900 uppercase tracking-wider">
                    Product Delivery Address
                  </h4>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] font-bold text-stone-700 mb-0.5">Full Name</label>
                      <input
                        type="text"
                        value={shippingName}
                        onChange={(e) => setShippingName(e.target.value)}
                        required
                        className="w-full px-3 py-2 rounded-xl border border-stone-300 text-xs focus:ring-2 focus:ring-amber-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-bold text-stone-700 mb-0.5">Phone Number</label>
                      <input
                        type="tel"
                        value={shippingPhone}
                        onChange={(e) => setShippingPhone(e.target.value)}
                        required
                        className="w-full px-3 py-2 rounded-xl border border-stone-300 text-xs focus:ring-2 focus:ring-amber-500 focus:outline-none"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-stone-700 mb-0.5">Delivery Address</label>
                    <textarea
                      rows={2}
                      value={shippingAddress}
                      onChange={(e) => setShippingAddress(e.target.value)}
                      required
                      placeholder="House/Flat No, Street, Landmark"
                      className="w-full px-3 py-2 rounded-xl border border-stone-300 text-xs focus:ring-2 focus:ring-amber-500 focus:outline-none"
                    />
                  </div>

                  <div className="grid grid-cols-3 gap-2">
                    <div>
                      <label className="block text-[11px] font-bold text-stone-700 mb-0.5">City</label>
                      <input
                        type="text"
                        value={shippingCity}
                        onChange={(e) => setShippingCity(e.target.value)}
                        required
                        className="w-full px-2.5 py-2 rounded-xl border border-stone-300 text-xs focus:ring-2 focus:ring-amber-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-bold text-stone-700 mb-0.5">State</label>
                      <input
                        type="text"
                        value={shippingState}
                        onChange={(e) => setShippingState(e.target.value)}
                        required
                        className="w-full px-2.5 py-2 rounded-xl border border-stone-300 text-xs focus:ring-2 focus:ring-amber-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-bold text-stone-700 mb-0.5">PIN Code</label>
                      <input
                        type="text"
                        value={shippingZip}
                        onChange={(e) => setShippingZip(e.target.value)}
                        required
                        className="w-full px-2.5 py-2 rounded-xl border border-stone-300 text-xs focus:ring-2 focus:ring-amber-500 focus:outline-none"
                      />
                    </div>
                  </div>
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
