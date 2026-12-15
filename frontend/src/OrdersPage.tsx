import { Alert, Button, Empty, List, Popconfirm, Spin } from 'antd';
import { useEffect, useState } from 'react';
import { ApiError, cancelDemoOrder, listDemoOrders } from './api';
import type { DemoOrder } from './api';
import type { AuthSession } from './types';

export function OrdersPage({ session, onBack, onSessionExpired }: {
  session: AuthSession;
  onBack: () => void;
  onSessionExpired: () => void;
}) {
  const [orders, setOrders] = useState<DemoOrder[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let ignore = false;
    listDemoOrders(session.user.id)
      .then((result) => {
        if (!ignore) { setOrders(result.orders); setHasMore(result.has_more); }
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError(reason instanceof Error ? reason.message : '订单加载失败');
      })
      .finally(() => { if (!ignore) setLoading(false); });
    return () => { ignore = true; };
  }, [session.user.id, onSessionExpired]);

  async function cancel(id: string) {
    if (busy) return;
    setBusy(id);
    setError(null);
    try {
      const updated = await cancelDemoOrder(session.user.id, id);
      setOrders((current) => current.map((order) => order.id === id ? updated : order));
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
      else setError(reason instanceof Error ? reason.message : '取消失败');
    } finally { setBusy(null); }
  }

  return <div className="application-page">
    <header className="advisor-header">
      <h1>我的演示订购</h1>
      <div><Button href="/apply">新增演示订购</Button><Button onClick={onBack}>返回商城</Button></div>
    </header>
    <main className="application-shell">
      <Alert type="info" showIcon message="教学演示订单均未支付、未承保，不产生正式保单。" />
      {error && <Alert type="error" showIcon message={error} />}
      {hasMore && <Alert type="info" message="当前展示最近100条演示订单。" />}
      {loading ? <Spin /> : <List dataSource={orders} locale={{ emptyText: <Empty description="暂无演示订购记录" /> }}
        renderItem={(order) => <List.Item actions={order.status === 'cancelled' ? [] : [
          <Popconfirm key="cancel" title="取消这笔演示订购？" onConfirm={() => cancel(order.id)}>
            <Button danger disabled={busy !== null} loading={busy === order.id}>取消订购</Button>
          </Popconfirm>,
        ]}>
          <List.Item.Meta title={order.items.map((item) => item.product_name).join('、')}
            description={<>
              <div>{order.order_number}</div>
              <div>{order.status_label} · 演示参考金额 ¥{order.total_premium}</div>
              <div>{new Date(order.created_at).toLocaleString()}</div>
            </>} />
        </List.Item>} />}
    </main>
  </div>;
}
