// @ts-nocheck
import { createApp } from '/static/base/melodiJS/index.js';
import { store } from './store.js?v=2';
import { router } from './router.js?v=2';

function loadLabels(): Record<string, string> {
  const el = document.getElementById('melodi-subscription-i18n');
  if (!el) return {};
  try {
    return JSON.parse(el.textContent || '{}');
  } catch (_err) {
    return {};
  }
}

function iconUrl(name: string, fill?: string): string {
  const fn = (window as any)._url;
  if (typeof fn === 'function') return fn('icons', fill ? { name, fill } : { name });
  const q = new URLSearchParams({ name });
  if (fill) q.set('fill', fill);
  return `/static_base_icons?${q.toString()}`;
}

function mountSubscriptionSpa() {
  const host = document.getElementById('melodi-subscription-app');
  if (!host) return;

  const labels = loadLabels();

  const app = createApp({
    data() {
      return {
        labels,
        loading: false,
        error: null as string | null,
        activeTab: 'subscriptions',
        kpiTotal: '0',
        kpiActive: '0',
        kpiPastDue: '0',
        kpiRevenue: '0',
        plans: [] as any[],
        subscriptions: [] as any[],
        cycles: [] as any[],
        catalogAvailable: false,
        catalogProducts: [] as any[],
        planModalOpen: false,
        subModalOpen: false,
        planForm: {
          product_id: '',
          code: '',
          name: '',
          scope: 'generic',
          pricing_model: 'fixed',
          price: 0,
          currency_code: 'XAF',
          billing_interval: 'monthly',
          trial_days: 0,
          grace_days: 14,
          entitlements_json: '{}',
        },
        subForm: {
          plan_id: '',
          subscriber_type: 'organization',
          subscriber_id: '',
          subscriber_label: '',
          quantity: 1,
        },
        subPage: 1,
        subPerPage: 20,
        planPage: 1,
        planPerPage: 20,
        cyclePage: 1,
        cyclePerPage: 20,
      };
    },
    computed: {
      paginatedSubscriptions(): any[] {
        const list = this.subscriptions || [];
        const helper = (window as any).melodi?.pagination;
        if (helper && typeof helper.slice === 'function') {
          return helper.slice(list, this.subPage, this.subPerPage);
        }
        const start = (this.subPage - 1) * this.subPerPage;
        return list.slice(start, start + this.subPerPage);
      },
      paginatedPlans(): any[] {
        const list = this.plans || [];
        const helper = (window as any).melodi?.pagination;
        if (helper && typeof helper.slice === 'function') {
          return helper.slice(list, this.planPage, this.planPerPage);
        }
        const start = (this.planPage - 1) * this.planPerPage;
        return list.slice(start, start + this.planPerPage);
      },
      paginatedCycles(): any[] {
        const list = this.cycles || [];
        const helper = (window as any).melodi?.pagination;
        if (helper && typeof helper.slice === 'function') {
          return helper.slice(list, this.cyclePage, this.cyclePerPage);
        }
        const start = (this.cyclePage - 1) * this.cyclePerPage;
        return list.slice(start, start + this.cyclePerPage);
      },
    },
    template: `
      <div>
        <div class="d-flex flex-column flex-md-row justify-content-between align-items-stretch align-items-md-center gap-3 mb-3">
          <div>
            <h1 class="h4 fw-bold mb-1">[[ labels.title ]]</h1>
            <p class="text-muted small mb-0">[[ labels.subtitle ]]</p>
          </div>
          <div class="d-flex flex-column flex-sm-row gap-2">
            <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" :disabled="loading" @click="refreshAll">
              <img :src="icon('refresh')" alt="" width="16" height="16">
              <span>[[ labels.refresh ]]</span>
            </button>
            <button type="button" class="ds-btn ds-btn-outline ds-btn-sm" @click="planModalOpen = true">
              <img :src="icon('layers')" alt="" width="16" height="16">
              <span>[[ labels.newPlan ]]</span>
            </button>
            <button type="button" class="ds-btn ds-btn-primary ds-btn-sm" @click="subModalOpen = true">
              <img :src="icon('add', 'white')" alt="" width="16" height="16">
              <span>[[ labels.newSubscription ]]</span>
            </button>
          </div>
        </div>

        <div v-if="error" class="ds-alert ds-alert-danger mb-3 d-flex justify-content-between align-items-center">
          <span>[[ error ]]</span>
          <button type="button" class="ds-close-btn" @click="error = null">✕</button>
        </div>

        <div class="row g-2 g-md-3 mb-3">
          <div class="col-6 col-md-3">
            <div class="sub-kpi-card">
              <div class="sub-kpi-value">[[ kpiTotal ]]</div>
              <div class="sub-kpi-label">[[ labels.kpiTotal ]]</div>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="sub-kpi-card">
              <div class="sub-kpi-value text-success">[[ kpiActive ]]</div>
              <div class="sub-kpi-label">[[ labels.kpiActive ]]</div>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="sub-kpi-card">
              <div class="sub-kpi-value text-warning">[[ kpiPastDue ]]</div>
              <div class="sub-kpi-label">[[ labels.kpiPastDue ]]</div>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="sub-kpi-card">
              <div class="sub-kpi-value">[[ kpiRevenue ]]</div>
              <div class="sub-kpi-label">[[ labels.kpiRevenue ]]</div>
            </div>
          </div>
        </div>

        <div class="d-flex flex-wrap gap-2 mb-3">
          <button type="button" class="ds-btn ds-btn-sm" :class="activeTab === 'subscriptions' ? 'ds-btn-primary' : 'ds-btn-outline'" @click="goTab('subscriptions')">[[ labels.tabSubscriptions ]]</button>
          <button type="button" class="ds-btn ds-btn-sm" :class="activeTab === 'plans' ? 'ds-btn-primary' : 'ds-btn-outline'" @click="goTab('plans')">[[ labels.tabPlans ]]</button>
          <button type="button" class="ds-btn ds-btn-sm" :class="activeTab === 'cycles' ? 'ds-btn-primary' : 'ds-btn-outline'" @click="goTab('cycles')">[[ labels.tabCycles ]]</button>
        </div>

        <div v-show="activeTab === 'subscriptions'" class="ds-card p-3">
          <div class="table-responsive">
            <table class="ds-table w-100">
              <thead>
                <tr>
                  <th>Référence</th>
                  <th>Souscripteur</th>
                  <th>Plan</th>
                  <th>Montant</th>
                  <th>Statut</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="sub in paginatedSubscriptions" :key="sub.subscription_id">
                  <td><strong>[[ sub.reference ]]</strong></td>
                  <td>[[ sub.subscriber_label ]]</td>
                  <td>[[ sub.plan_name || sub.plan_code ]]</td>
                  <td>[[ sub.total_amount ]] [[ sub.currency_code ]]</td>
                  <td><span class="ds-badge">[[ sub.status ]]</span></td>
                  <td class="d-flex gap-1">
                    <button type="button" class="ds-btn ds-btn-outline ds-btn-sm" @click="renewSub(sub.subscription_id)">[[ labels.renew ]]</button>
                    <button type="button" class="ds-btn ds-btn-outline ds-btn-sm" @click="cancelSub(sub.subscription_id)">[[ labels.terminate ]]</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <ds-pagination
            :page="subPage"
            :per-page="subPerPage"
            :total="subscriptions.length"
            @page-change="onSubPageChange"
            @per-page-change="onSubPerPageChange"
          ></ds-pagination>
        </div>

        <div v-show="activeTab === 'plans'" class="ds-card p-3">
          <div class="table-responsive">
            <table class="ds-table w-100">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Nom</th>
                  <th>Produit catalogue</th>
                  <th>Scope</th>
                  <th>Prix</th>
                  <th>Cycle</th>
                  <th>Grâce (j)</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="plan in paginatedPlans" :key="plan.plan_id">
                  <td><code>[[ plan.code ]]</code></td>
                  <td><strong>[[ plan.name ]]</strong></td>
                  <td>
                    <a v-if="plan.product_id" href="/admin/melodi_product/#/products" class="ds-badge text-decoration-none">[[ plan.product_id ]]</a>
                    <span v-else class="text-muted small">-</span>
                  </td>
                  <td>[[ plan.scope ]]</td>
                  <td>[[ plan.price ]] [[ plan.currency_code ]]</td>
                  <td>[[ plan.billing_interval ]]</td>
                  <td>[[ plan.grace_days ]]</td>
                </tr>
              </tbody>
            </table>
          </div>
          <ds-pagination
            :page="planPage"
            :per-page="planPerPage"
            :total="plans.length"
            @page-change="onPlanPageChange"
            @per-page-change="onPlanPerPageChange"
          ></ds-pagination>
        </div>

        <div v-show="activeTab === 'cycles'" class="ds-card p-3">
          <div class="table-responsive">
            <table class="ds-table w-100">
              <thead>
                <tr>
                  <th>Cycle</th>
                  <th>Abonnement</th>
                  <th>Montant</th>
                  <th>Statut</th>
                  <th>Payé le</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="c in paginatedCycles" :key="c.cycle_id">
                  <td><code>[[ c.cycle_id ]]</code></td>
                  <td>[[ c.subscription_id ]]</td>
                  <td>[[ c.amount ]] [[ c.currency_code ]]</td>
                  <td><span class="ds-badge">[[ c.status ]]</span></td>
                  <td>[[ c.paid_at || '-' ]]</td>
                </tr>
              </tbody>
            </table>
          </div>
          <ds-pagination
            :page="cyclePage"
            :per-page="cyclePerPage"
            :total="cycles.length"
            @page-change="onCyclePageChange"
            @per-page-change="onCyclePerPageChange"
          ></ds-pagination>
        </div>

        <!-- Modal Nouveau Plan -->
        <div v-if="planModalOpen" class="sub-modal-backdrop">
          <div class="ds-card p-3 p-md-4 sub-modal-card">
            <h2 class="h5 mb-3">[[ labels.newPlan ]]</h2>
            <div class="row g-2 mb-3">
              <div v-if="catalogAvailable" class="col-12">
                <select class="ds-input w-100" v-model="planForm.product_id" @change="onCatalogProductSelected">
                  <option value="">-- Créer automatiquement un produit dans melodi_product --</option>
                  <option v-for="prod in catalogProducts" :key="prod.id" :value="prod.id">[[ prod.name ]] ([[ prod.sku ]] · [[ prod.unit_price ]] [[ prod.currency_code ]])</option>
                </select>
              </div>
              <div class="col-12 col-md-6"><input class="ds-input w-100" v-model="planForm.code" placeholder="Code (ex: pro_monthly)"></div>
              <div class="col-12 col-md-6"><input class="ds-input w-100" v-model="planForm.name" placeholder="Nom du plan"></div>
              <div class="col-6 col-md-4"><input type="number" class="ds-input w-100" v-model="planForm.price" placeholder="Prix"></div>
              <div class="col-6 col-md-4">
                <select class="ds-input w-100" v-model="planForm.billing_interval">
                  <option value="monthly">Mensuel</option>
                  <option value="quarterly">Trimestriel</option>
                  <option value="yearly">Annuel</option>
                  <option value="one_time">Unique</option>
                </select>
              </div>
              <div class="col-12 col-md-4"><input class="ds-input w-100" v-model="planForm.currency_code" placeholder="Devise (XAF)"></div>
            </div>
            <div class="d-flex justify-content-end gap-2">
              <button type="button" class="ds-btn ds-btn-outline ds-btn-sm" @click="planModalOpen = false">[[ labels.cancel ]]</button>
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm" @click="submitPlan">[[ labels.save ]]</button>
            </div>
          </div>
        </div>

        <!-- Modal Nouvel Abonnement -->
        <div v-if="subModalOpen" class="sub-modal-backdrop">
          <div class="ds-card p-3 p-md-4 sub-modal-card">
            <h2 class="h5 mb-3">[[ labels.newSubscription ]]</h2>
            <div class="row g-2 mb-3">
              <div class="col-12">
                <select class="ds-input w-100" v-model="subForm.plan_id">
                  <option value="">-- Choisir un plan --</option>
                  <option v-for="p in plans" :key="p.plan_id" :value="p.plan_id">[[ p.name ]] ([[ p.price ]] [[ p.currency_code ]])</option>
                </select>
              </div>
              <div class="col-12 col-md-6"><input class="ds-input w-100" v-model="subForm.subscriber_id" placeholder="ID Souscripteur"></div>
              <div class="col-12 col-md-6"><input class="ds-input w-100" v-model="subForm.subscriber_label" placeholder="Nom Souscripteur"></div>
            </div>
            <div class="d-flex justify-content-end gap-2">
              <button type="button" class="ds-btn ds-btn-outline ds-btn-sm" @click="subModalOpen = false">[[ labels.cancel ]]</button>
              <button type="button" class="ds-btn ds-btn-primary ds-btn-sm" @click="submitSubscription">[[ labels.save ]]</button>
            </div>
          </div>
        </div>
      </div>
    `,
    methods: {
      icon(name: string, fill?: string) {
        return iconUrl(name, fill);
      },
      syncFromStore() {
        const st = this.$store.state;
        this.loading = Boolean(st.loading);
        this.error = st.error || null;
        this.kpiTotal = String(st.stats?.total ?? 0);
        this.kpiActive = String(st.stats?.active ?? 0);
        this.kpiPastDue = String(st.stats?.past_due ?? 0);
        this.kpiRevenue = String(st.stats?.active_revenue ?? 0);
        this.plans = Array.isArray(st.plans) ? [...st.plans] : [];
        this.subscriptions = Array.isArray(st.subscriptions) ? [...st.subscriptions] : [];
        this.cycles = Array.isArray(st.cycles) ? [...st.cycles] : [];
        this.catalogAvailable = Boolean(st.catalogAvailable);
        this.catalogProducts = Array.isArray(st.catalogProducts) ? [...st.catalogProducts] : [];
      },
      onCatalogProductSelected() {
        const pid = this.planForm.product_id;
        if (!pid) return;
        const found = this.catalogProducts.find((p: any) => p.id === pid);
        if (!found) return;
        if (!this.planForm.code && found.sku) this.planForm.code = String(found.sku).toLowerCase();
        if (!this.planForm.name && found.name) this.planForm.name = found.name;
        if (!this.planForm.price && found.unit_price !== undefined) this.planForm.price = Number(found.unit_price);
        if (found.currency_code) this.planForm.currency_code = found.currency_code;
      },
      async refreshAll() {
        this.loading = true;
        await this.$store.dispatch('fetchAll');
        this.syncFromStore();
      },
      goTab(tab: string) {
        this.activeTab = tab;
        this.$store.commit('SET_TAB', tab);
        this.$router.push(`/${tab}`);
      },
      onSubPageChange(e: CustomEvent) {
        this.subPage = Number(e?.detail?.page) || 1;
      },
      onSubPerPageChange(e: CustomEvent) {
        this.subPerPage = Number(e?.detail?.perPage) || 20;
        this.subPage = 1;
      },
      onPlanPageChange(e: CustomEvent) {
        this.planPage = Number(e?.detail?.page) || 1;
      },
      onPlanPerPageChange(e: CustomEvent) {
        this.planPerPage = Number(e?.detail?.perPage) || 20;
        this.planPage = 1;
      },
      onCyclePageChange(e: CustomEvent) {
        this.cyclePage = Number(e?.detail?.page) || 1;
      },
      onCyclePerPageChange(e: CustomEvent) {
        this.cyclePerPage = Number(e?.detail?.perPage) || 20;
        this.cyclePage = 1;
      },
      async submitPlan() {
        await this.$store.dispatch('createPlan', { ...this.planForm });
        this.syncFromStore();
        this.planModalOpen = false;
      },
      async submitSubscription() {
        await this.$store.dispatch('createSubscription', { ...this.subForm });
        this.syncFromStore();
        this.subModalOpen = false;
      },
      async renewSub(id: string) {
        await this.$store.dispatch('renewSubscription', id);
        this.syncFromStore();
      },
      async cancelSub(id: string) {
        await this.$store.dispatch('cancelSubscription', id);
        this.syncFromStore();
      },
    },
    mounted() {
      const hash = (window.location.hash || '').replace(/^#\/?/, '').split('?')[0];
      if (['subscriptions', 'plans', 'cycles'].includes(hash)) {
        this.activeTab = hash;
        this.$store.commit('SET_TAB', hash);
      }
      this.refreshAll();
    },
  });

  app.use(store);
  app.use(router);
  app.mount('#melodi-subscription-app');
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', mountSubscriptionSpa);
} else {
  mountSubscriptionSpa();
}
