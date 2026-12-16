// @ts-nocheck
import { MelodiRouter } from '/static/base/melodiJS/index.js';
import { store } from './store.js?v=2';

const EmptyView = { template: '<div></div>' };

export const router = new MelodiRouter({
  mode: 'hash',
  routes: [
    { path: '/', name: 'subscriptions', component: EmptyView },
    { path: '/subscriptions', name: 'subscriptions', component: EmptyView },
    { path: '/plans', name: 'plans', component: EmptyView },
    { path: '/cycles', name: 'cycles', component: EmptyView },
    { path: '*', name: 'subscriptions', component: EmptyView },
  ],
});

router.afterEach((to: any) => {
  const tab = (to?.name || 'subscriptions') as string;
  store.commit('SET_TAB', tab);
});
