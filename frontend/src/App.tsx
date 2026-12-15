import { useCallback, useEffect, useState } from 'react';
import { Alert, Spin } from 'antd';

import { AdvisorPage } from './AdvisorPage';
import { ApplicationPage } from './ApplicationPage';
import { getSession, logout as logoutRequest } from './auth';
import { HomePage } from './HomePage';
import { OrdersPage } from './OrdersPage';
import type { AuthSession } from './types';

function navigate(path: string) {
  window.history.pushState({}, '', path);
  window.dispatchEvent(new PopStateEvent('popstate'));
}

function applyPath(target: { productId: string; planId: string; itemId: string }) {
  const params = new URLSearchParams({
    product_id: target.productId,
    plan_id: target.planId,
    item_id: target.itemId,
  });
  return `/apply?${params.toString()}`;
}

export default function App() {
  const [path, setPath] = useState(window.location.pathname);
  const [session, setSession] = useState<AuthSession | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    window.localStorage.removeItem('insurance-mall-auth-v2');
    getSession()
      .then((value) => { if (!ignore) setSession(value); })
      .catch((reason) => {
        if (!ignore) setAuthError(reason instanceof Error ? reason.message : '登录状态加载失败');
      })
      .finally(() => { if (!ignore) setCheckingSession(false); });
    return () => { ignore = true; };
  }, []);

  useEffect(() => {
    const updatePath = () => setPath(window.location.pathname);
    window.addEventListener('popstate', updatePath);
    return () => window.removeEventListener('popstate', updatePath);
  }, []);

  function authenticated(nextSession: AuthSession) {
    setAuthError(null);
    setSession(nextSession);
  }

  async function logout() {
    try {
      await logoutRequest();
      setSession(null);
      if (path === '/advisor' || path === '/apply' || path === '/orders') navigate('/');
    } catch (reason) {
      setAuthError(reason instanceof Error ? reason.message : '退出失败，请重试');
    }
  }

  const sessionExpired = useCallback(() => {
    setSession(null);
    navigate('/');
  }, []);

  if (checkingSession) return <Spin fullscreen tip="正在确认登录状态" />;

  if (path === '/advisor' && session) {
    return (
      <AdvisorPage
        key={session.user.id}
        session={session}
        onBack={() => navigate('/')}
        onSessionExpired={sessionExpired}
        onApplyProduct={(target) => navigate(applyPath(target))}
      />
    );
  }


  if (path === '/orders' && session) {
    return <OrdersPage key={session.user.id} session={session}
      onBack={() => navigate('/')} onSessionExpired={sessionExpired} />;
  }

  if (path === '/apply' && session) {
    return (
      <ApplicationPage
        key={session.user.id}
        session={session}
        onBack={() => navigate('/advisor')}
        onSessionExpired={sessionExpired}
      />
    );
  }

  return (
    <>
      {authError && <Alert type="error" showIcon message={authError} closable onClose={() => setAuthError(null)} />}
    <HomePage
      key={path}
      session={session}
      initialAuthOpen={path === '/advisor' || path === '/apply' || path === '/orders'}
      onAuthenticated={authenticated}
      onLogout={() => { void logout(); }}
      onConsult={() => navigate(path === '/apply' || path === '/orders'
        ? window.location.pathname + window.location.search : '/advisor')}
      onPurchase={(productId) => navigate(`/apply?product_id=${productId}`)}
    />
    </>
  );
}
