// @ts-nocheck
import { MelodiStore } from '/static/base/melodiJS/index.js';

const API_BASE = '/api/melodi_subscription';

function unwrapData(res: any, fallback: any = []): any {
  if (!res) return fallback;
  if (typeof res === 'object' && 'data' in res && res.data !== undefined) return res.data;
  return res;
}

export const store = new MelodiStore({
  state: {
    loading: false,
    error: null as string | null,
    activeTab: 'subscriptions',
    search: '',
    stats: {
      total: 0,
      active: 0,
      past_due: 0,
      active_revenue: 0,
      active_plans: 0,
    },
    plans: [] as any[],
    subscriptions: [] as any[],
    cycles: [] as any[],
    catalogAvailable: false,
    catalogProducts: [] as any[],
  },
  mutations: {
    SET_LOADING(state: any, val: boolean) {
      state.loading = val;
    },
    SET_ERROR(state: any, msg: string | null) {
      state.error = msg;
    },
    SET_TAB(state: any, tab: string) {
      state.activeTab = tab;
    },
    SET_SEARCH(state: any, val: string) {
      state.search = val;
    },
    SET_STATS(state: any, stats: any) {
      state.stats = stats || state.stats;
    },
    SET_PLANS(state: any, plans: any[]) {
      state.plans = plans || [];
    },
    SET_SUBSCRIPTIONS(state: any, subs: any[]) {
      state.subscriptions = subs || [];
    },
    SET_CYCLES(state: any, cycles: any[]) {
      state.cycles = cycles || [];
    },
    SET_CATALOG_PRODUCTS(state: any, payload: { available?: boolean; items?: any[] }) {
      state.catalogAvailable = Boolean(payload?.available);
      state.catalogProducts = Array.isArray(payload?.items) ? payload.items : [];
    },
  },
  actions: {
    async fetchAll({ commit, state }: any) {
      commit('SET_LOADING', true);
      commit('SET_ERROR', null);
      try {
        const api = (window as any).melodi.api;
        const [statsRes, plansRes, subsRes, cyclesRes, catalogRes] = await Promise.all([
          api.get(`${API_BASE}/stats`, { cache: { strategy: 'network-first', tags: ['subscriptions'] } }),
          api.get(`${API_BASE}/plans`, { params: state.search ? { search: state.search } : {}, cache: { strategy: 'stale-while-revalidate', tags: ['subscription_plans'] } }),
          api.get(`${API_BASE}/subscriptions`, { params: state.search ? { search: state.search } : {}, cache: { strategy: 'network-first', tags: ['subscriptions'] } }),
          api.get(`${API_BASE}/cycles`, { cache: { strategy: 'network-first', tags: ['subscriptions'] } }),
          api.get(`${API_BASE}/catalog-products`, { cache: { strategy: 'stale-while-revalidate', tags: ['subscription_catalog_products'] } }).catch(() => ({ data: { available: false, items: [] } })),
        ]);
        commit('SET_STATS', unwrapData(statsRes, {}));
        commit('SET_PLANS', unwrapData(plansRes, []));
        commit('SET_SUBSCRIPTIONS', unwrapData(subsRes, []));
        commit('SET_CYCLES', unwrapData(cyclesRes, []));
        commit('SET_CATALOG_PRODUCTS', unwrapData(catalogRes, { available: false, items: [] }));
      } catch (err: any) {
        commit('SET_ERROR', err?.message || 'Erreur lors du chargement des abonnements.');
        if ((window as any).melodi?.errorTracker) {
          (window as any).melodi.errorTracker.captureException(err, { code: 'melodi_subscription.fetch_all_failed' });
        }
      } finally {
        commit('SET_LOADING', false);
      }
    },
    async createPlan({ dispatch }: any, payload: any) {
      const api = (window as any).melodi.api;
      await api.post(`${API_BASE}/plans`, payload, { notifyOnSuccess: 'Plan créé.' });
      api.cache?.invalidateTag?.('subscription_plans');
      await dispatch('fetchAll');
    },
    async createSubscription({ dispatch }: any, payload: any) {
      const api = (window as any).melodi.api;
      await api.post(`${API_BASE}/subscriptions`, payload, { notifyOnSuccess: 'Abonnement créé.' });
      api.cache?.invalidateTag?.('subscriptions');
      await dispatch('fetchAll');
    },
    async renewSubscription({ dispatch }: any, subscriptionId: string) {
      const api = (window as any).melodi.api;
      await api.post(`${API_BASE}/subscriptions/renew`, { subscription_id: subscriptionId }, { notifyOnSuccess: 'Abonnement renouvelé.' });
      api.cache?.invalidateTag?.('subscriptions');
      await dispatch('fetchAll');
    },
    async cancelSubscription({ dispatch }: any, subscriptionId: string) {
      const api = (window as any).melodi.api;
      await api.post(`${API_BASE}/subscriptions/cancel`, { subscription_id: subscriptionId, immediate: true }, { notifyOnSuccess: 'Abonnement résilié.' });
      api.cache?.invalidateTag?.('subscriptions');
      await dispatch('fetchAll');
    },
  },
});
