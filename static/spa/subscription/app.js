import{createApp as c}from"/static/base/melodiJS/index.js";import{store as o}from"./store.js?v=2";import{router as d}from"./router.js?v=2";function r(){const a=document.getElementById("melodi-subscription-i18n");if(!a)return{};try{return JSON.parse(a.textContent||"{}")}catch{return{}}}function p(a,i){const n=window._url;if(typeof n=="function")return n("icons",i?{name:a,fill:i}:{name:a});const t=new URLSearchParams({name:a});return i&&t.set("fill",i),`/static_base_icons?${t.toString()}`}function l(){if(!document.getElementById("melodi-subscription-app"))return;const i=r(),n=c({data(){return{labels:i,loading:!1,error:null,activeTab:"subscriptions",kpiTotal:"0",kpiActive:"0",kpiPastDue:"0",kpiRevenue:"0",plans:[],subscriptions:[],cycles:[],catalogAvailable:!1,catalogProducts:[],planModalOpen:!1,subModalOpen:!1,planForm:{product_id:"",code:"",name:"",scope:"generic",pricing_model:"fixed",price:0,currency_code:"XAF",billing_interval:"monthly",trial_days:0,grace_days:14,entitlements_json:"{}"},subForm:{plan_id:"",subscriber_type:"organization",subscriber_id:"",subscriber_label:"",quantity:1},subPage:1,subPerPage:20,planPage:1,planPerPage:20,cyclePage:1,cyclePerPage:20}},computed:{paginatedSubscriptions(){const t=this.subscriptions||[],s=window.melodi?.pagination;if(s&&typeof s.slice=="function")return s.slice(t,this.subPage,this.subPerPage);const e=(this.subPage-1)*this.subPerPage;return t.slice(e,e+this.subPerPage)},paginatedPlans(){const t=this.plans||[],s=window.melodi?.pagination;if(s&&typeof s.slice=="function")return s.slice(t,this.planPage,this.planPerPage);const e=(this.planPage-1)*this.planPerPage;return t.slice(e,e+this.planPerPage)},paginatedCycles(){const t=this.cycles||[],s=window.melodi?.pagination;if(s&&typeof s.slice=="function")return s.slice(t,this.cyclePage,this.cyclePerPage);const e=(this.cyclePage-1)*this.cyclePerPage;return t.slice(e,e+this.cyclePerPage)}},template:`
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
          <button type="button" class="ds-close-btn" @click="error = null">\u2715</button>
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
                  <th>R\xE9f\xE9rence</th>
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
                  <th>Gr\xE2ce (j)</th>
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
                  <th>Pay\xE9 le</th>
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
                  <option value="">-- Cr\xE9er automatiquement un produit dans melodi_product --</option>
                  <option v-for="prod in catalogProducts" :key="prod.id" :value="prod.id">[[ prod.name ]] ([[ prod.sku ]] \xB7 [[ prod.unit_price ]] [[ prod.currency_code ]])</option>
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
    `,methods:{icon(t,s){return p(t,s)},syncFromStore(){const t=this.$store.state;this.loading=!!t.loading,this.error=t.error||null,this.kpiTotal=String(t.stats?.total??0),this.kpiActive=String(t.stats?.active??0),this.kpiPastDue=String(t.stats?.past_due??0),this.kpiRevenue=String(t.stats?.active_revenue??0),this.plans=Array.isArray(t.plans)?[...t.plans]:[],this.subscriptions=Array.isArray(t.subscriptions)?[...t.subscriptions]:[],this.cycles=Array.isArray(t.cycles)?[...t.cycles]:[],this.catalogAvailable=!!t.catalogAvailable,this.catalogProducts=Array.isArray(t.catalogProducts)?[...t.catalogProducts]:[]},onCatalogProductSelected(){const t=this.planForm.product_id;if(!t)return;const s=this.catalogProducts.find(e=>e.id===t);s&&(!this.planForm.code&&s.sku&&(this.planForm.code=String(s.sku).toLowerCase()),!this.planForm.name&&s.name&&(this.planForm.name=s.name),!this.planForm.price&&s.unit_price!==void 0&&(this.planForm.price=Number(s.unit_price)),s.currency_code&&(this.planForm.currency_code=s.currency_code))},async refreshAll(){this.loading=!0,await this.$store.dispatch("fetchAll"),this.syncFromStore()},goTab(t){this.activeTab=t,this.$store.commit("SET_TAB",t),this.$router.push(`/${t}`)},onSubPageChange(t){this.subPage=Number(t?.detail?.page)||1},onSubPerPageChange(t){this.subPerPage=Number(t?.detail?.perPage)||20,this.subPage=1},onPlanPageChange(t){this.planPage=Number(t?.detail?.page)||1},onPlanPerPageChange(t){this.planPerPage=Number(t?.detail?.perPage)||20,this.planPage=1},onCyclePageChange(t){this.cyclePage=Number(t?.detail?.page)||1},onCyclePerPageChange(t){this.cyclePerPage=Number(t?.detail?.perPage)||20,this.cyclePage=1},async submitPlan(){await this.$store.dispatch("createPlan",{...this.planForm}),this.syncFromStore(),this.planModalOpen=!1},async submitSubscription(){await this.$store.dispatch("createSubscription",{...this.subForm}),this.syncFromStore(),this.subModalOpen=!1},async renewSub(t){await this.$store.dispatch("renewSubscription",t),this.syncFromStore()},async cancelSub(t){await this.$store.dispatch("cancelSubscription",t),this.syncFromStore()}},mounted(){const t=(window.location.hash||"").replace(/^#\/?/,"").split("?")[0];["subscriptions","plans","cycles"].includes(t)&&(this.activeTab=t,this.$store.commit("SET_TAB",t)),this.refreshAll()}});n.use(o),n.use(d),n.mount("#melodi-subscription-app")}document.readyState==="loading"?document.addEventListener("DOMContentLoaded",l):l();
//# sourceMappingURL=app.js.map
