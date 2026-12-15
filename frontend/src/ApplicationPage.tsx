import { ArrowLeftOutlined, SafetyCertificateOutlined } from '@ant-design/icons';
import { Alert, Button, Descriptions, Select, Spin } from 'antd';
import { useEffect, useState } from 'react';

import { ApiError, confirmDemoOrder, createDemoQuote, getDemoQuote, listProducts } from './api';
import type { DemoOrder, DemoQuote } from './api';
import type { AuthSession, Product } from './types';

interface ApplicationPageProps {
  session: AuthSession;
  onBack: () => void;
  onSessionExpired: () => void;
}

export function ApplicationPage({ session, onBack, onSessionExpired }: ApplicationPageProps) {
  const [products, setProducts] = useState<Product[]>([]);
  const [productId, setProductId] = useState<number | undefined>();
  const [quote, setQuote] = useState<DemoQuote | null>(null);
  const [order, setOrder] = useState<DemoOrder | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const params = new URLSearchParams(window.location.search);
        const quoteId = params.get('quote_id');
        const loaded = await listProducts('all');
        if (ignore) return;
        setProducts(loaded);
        if (quoteId) {
          const saved = await getDemoQuote(session.user.id, quoteId);
          if (ignore) return;
          setQuote(saved);
          setProductId(saved.product_id);
        } else {
          const requested = Number(params.get('product_id'));
          if (loaded.some((product) => product.id === requested)) setProductId(requested);
        }
      } catch (reason) {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) {
          onSessionExpired();
          return;
        }
        setError(reason instanceof Error ? reason.message : '加载失败');
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    void load();
    return () => { ignore = true; };
  }, [onSessionExpired, session.user.id]);

  function fail(reason: unknown) {
    if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
    else setError(reason instanceof Error ? reason.message : '操作失败，请重试');
  }

  async function quoteProduct() {
    if (!productId || busy) return;
    setBusy(true);
    setError(null);
    try {
      const saved = await createDemoQuote(session.user.id, productId);
      setQuote(saved);
      window.history.replaceState({}, '', `/apply?quote_id=${saved.id}`);
    } catch (reason) { fail(reason); }
    finally { setBusy(false); }
  }

  async function confirm() {
    if (!quote || busy || order) return;
    setBusy(true);
    setError(null);
    try { setOrder(await confirmDemoOrder(session.user.id, quote.id)); }
    catch (reason) { fail(reason); }
    finally { setBusy(false); }
  }

  return (
    <div className="application-page">
      <header className="advisor-header">
        <div className="brand">
          <span className="brand__mark"><SafetyCertificateOutlined /></span>
          <span><strong>安心保</strong><small>教学演示订购</small></span>
        </div>
        <div>
          <Button href="/orders">我的演示订单</Button>
          <Button icon={<ArrowLeftOutlined />} onClick={onBack}>返回顾问</Button>
        </div>
      </header>
      <main className="application-shell">
        <Alert type="info" showIcon message="教学演示：未支付、未承保，不产生正式保单。金额使用产品起步价，仅供演示。" />
        {error && <Alert type="error" showIcon message={error} />}
        {loading ? <Spin /> : <section className="application-flow">
          {order ? <>
            <Alert type="success" showIcon message={order.status_label}
              description={`订单号 ${order.order_number}。记录已保存，顾问可跨会话查询。`} />
            <p>{order.notice}</p>
            <Button href="/orders">查看我的演示订单</Button>
          </> : <>
            <h2>选择产品</h2>
            <Select<number> value={productId} disabled={busy} placeholder="请选择产品"
              style={{ width: '100%' }} options={products.map((product) => ({
                value: product.id, label: product.name,
              }))} onChange={(value) => {
                setProductId(value);
                setQuote(null);
                setError(null);
                window.history.replaceState({}, '', `/apply?product_id=${value}`);
              }} />
            <div className="application-actions">
              <Button loading={busy} disabled={!productId} onClick={() => void quoteProduct()}>获取演示报价</Button>
            </div>
            {quote && <>
              <Descriptions title="确认演示订购" column={1}>
                <Descriptions.Item label="产品">{quote.product_name}</Descriptions.Item>
                <Descriptions.Item label="保险公司">{quote.insurer}</Descriptions.Item>
                <Descriptions.Item label="演示参考金额">¥{quote.total_premium}</Descriptions.Item>
                <Descriptions.Item label="报价有效期">{new Date(quote.expires_at).toLocaleString()}</Descriptions.Item>
              </Descriptions>
              <p>{quote.notice}</p>
              <Button type="primary" loading={busy} disabled={Date.parse(quote.expires_at) <= Date.now()}
                onClick={() => void confirm()}>确认演示订购</Button>
            </>}
          </>}
        </section>}
      </main>
    </div>
  );
}
