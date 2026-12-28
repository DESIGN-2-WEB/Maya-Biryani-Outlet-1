import { Suspense, lazy, useEffect, useMemo, useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { getUser } from '../../api/session';
import { RESTAURANT } from '../../config/settings';
import RequireAuth from '../../components/auth/RequireAuth';
import SharedHeader from '../../components/layout/SharedHeader';
// Shared portal chrome (page shell, header, settings form fields); loaded
// here so it keeps its place in the stylesheet order.
import '../../styles/shared.css';
import SharedLogin from '../../components/auth/SharedLogin';
import { PORTALS } from '../../config/portals';
import { ADMIN, ROLES, SYSADMIN, isAdmin } from '../../config/roles';
import {
  AddCategoryModal,
  AddMenuItemModal,
  DeleteCategoryModal,
  DeleteMenuModal,
  EditMenuModal,
} from '../../components/settings';
import useMenu from '../../hooks/useMenu';
import { creditLine } from '../../utils/format';
import { loadAhead } from '../../utils/staleVersion';
import BillingDashboard from './BillingDashboard';

// Analytics pulls in Chart.js, which the till itself never needs. Loading it
// on demand keeps the billing screen's bundle small on the counter terminal.
const loadAnalytics = () => import('./analytics/AnalyticsDashboard');
const AnalyticsDashboard = lazy(loadAnalytics);
// Management is opened now and then by the admin; load it on demand too.
const ManagementPage = lazy(() => import('./ManagementPage'));

const LOGIN_PATH = `${PORTALS.billing.path}/login`;

const NO_MODAL = null;

function AnalyticsPortal() {
  const handleDownload = () => window.dispatchEvent(new Event('analytics:download'));

  return (
    <div className="page-shell analytics-portal">
      <SharedHeader
        titleText="Analytics Dashboard"
        showBackBtn
        backRoute="/billing"
        showSettingsBtn={false}
        showDownloadBtn
        onDownload={handleDownload}
        showHeaderInfo={false}
        loginPath={LOGIN_PATH}
      />
      <Suspense fallback={<p className="analytics-message">Loading analytics…</p>}>
        <AnalyticsDashboard />
      </Suspense>
    </div>
  );
}

function BillingPortal() {
  const user = useMemo(() => getUser() || {}, []);
  const admin = isAdmin(user);

  const [openModal, setOpenModal] = useState(NO_MODAL);
  // Item view or Category view: at most one arrangement is open at a time.
  const [arrangeMode, setArrangeMode] = useState(null);
  const toggleArrange = (mode) => setArrangeMode((current) => (current === mode ? null : mode));

  // One copy of the menu for the till and the menu dialogs.
  const menu = useMenu();

  // Analytics is a big download (the charts): fetch it while the admin is
  // still on the till, so it opens at once.
  useEffect(() => {
    if (!admin) return undefined;
    const timer = setTimeout(() => loadAhead(loadAnalytics), 3000);
    return () => clearTimeout(timer);
  }, [admin]);

  const close = () => setOpenModal(NO_MODAL);
  const modalProps = { onClose: close, onRefresh: menu.reload };

  return (
    <div className="page-shell">
      <SharedHeader
        titleText={PORTALS.billing.name}
        showAnalyticsBtn={admin}
        loginPath={LOGIN_PATH}
        onAddCategory={() => setOpenModal('addCategory')}
        onDeleteCategory={() => setOpenModal('deleteCategory')}
        onAddMenu={() => setOpenModal('addMenu')}
        onEditMenu={() => setOpenModal('editMenu')}
        onDeleteMenu={() => setOpenModal('deleteMenu')}
        itemView={arrangeMode === 'items'}
        onItemView={() => toggleArrange('items')}
        categoryView={arrangeMode === 'categories'}
        onCategoryView={() => toggleArrange('categories')}
      />

      <BillingDashboard
        menu={menu}
        itemView={arrangeMode === 'items'}
        categoryView={arrangeMode === 'categories'}
        onCloseArrange={() => setArrangeMode(null)}
      />

      <footer className="page-footer" role="contentinfo">
        <b>{creditLine(RESTAURANT.credit)}</b>
      </footer>

      {openModal === 'addCategory' && <AddCategoryModal {...modalProps} />}
      {openModal === 'deleteCategory' && <DeleteCategoryModal {...modalProps} categories={menu.categories} items={menu.items} />}
      {openModal === 'addMenu' && <AddMenuItemModal {...modalProps} categories={menu.categories} />}
      {openModal === 'editMenu' && <EditMenuModal {...modalProps} categories={menu.categories} items={menu.items} />}
      {openModal === 'deleteMenu' && <DeleteMenuModal {...modalProps} categories={menu.categories} items={menu.items} />}
    </div>
  );
}

export default function BillingApp() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <RequireAuth roles={ROLES} loginPath={LOGIN_PATH}>
            <BillingPortal />
          </RequireAuth>
        }
      />
      <Route
        path="/analytics"
        element={
          <RequireAuth roles={[ADMIN, SYSADMIN]} loginPath={LOGIN_PATH}>
            <AnalyticsPortal />
          </RequireAuth>
        }
      />
      <Route
        path="/management"
        element={
          <RequireAuth roles={ROLES} loginPath={LOGIN_PATH}>
            <Suspense fallback={<p className="menu-message">Loading…</p>}>
              <ManagementPage loginPath={LOGIN_PATH} />
            </Suspense>
          </RequireAuth>
        }
      />
      <Route
        path="/login"
        element={
          <SharedLogin
            portal={PORTALS.billing}
            targetRole={ROLES}
          />
        }
      />
      <Route path="*" element={<Navigate to="/billing" replace />} />
    </Routes>
  );
}
