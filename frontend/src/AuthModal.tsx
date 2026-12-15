import { LockOutlined, UserOutlined } from '@ant-design/icons';
import { Alert, Button, Form, Input, Modal, Segmented } from 'antd';
import { useEffect, useState } from 'react';

import { login, register } from './auth';
import type { AuthSession } from './types';

interface AuthModalProps {
  open: boolean;
  onCancel: () => void;
  onSuccess: (session: AuthSession) => void;
}

interface AuthFormValues {
  username: string;
  email?: string;
  display_name?: string;
  password: string;
  confirm_password?: string;
}

export function AuthModal({ open, onCancel, onSuccess }: AuthModalProps) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form] = Form.useForm<AuthFormValues>();

  useEffect(() => {
    if (open) {
      setError(null);
      form.resetFields();
    }
  }, [open, mode, form]);

  async function submit(values: AuthFormValues) {
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const session = mode === 'register'
        ? await register({
            username: values.username.trim(),
            email: values.email!.trim(),
            password: values.password,
            display_name: values.display_name?.trim() || undefined,
          })
        : await login({ username: values.username.trim(), password: values.password });
      onSuccess(session);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '登录失败，请稍后重试');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal open={open} title={null} footer={null} width={420}
      onCancel={onCancel} destroyOnHidden centered
      closable={!submitting} maskClosable={!submitting} keyboard={!submitting}>
      <div className="auth-modal__header">
        <h2>欢迎来到安心保</h2>
        <p>登录后可使用智能顾问服务</p>
      </div>
      <Segmented value={mode} disabled={submitting} block
        options={[{ label: '登录', value: 'login' }, { label: '注册', value: 'register' }]}
        onChange={(value) => setMode(value as 'login' | 'register')} />
      {error && <Alert type="error" showIcon message={error} />}
      <Form<AuthFormValues> form={form} layout="vertical" onFinish={submit}
        requiredMark={false} disabled={submitting}>
        <Form.Item label={mode === 'login' ? '用户名或邮箱' : '用户名'} name="username"
          rules={mode === 'register'
            ? [{ required: true, pattern: /^[a-zA-Z0-9_]{3,32}$/, message: '请输入3至32位字母、数字或下划线' }]
            : [{ required: true, whitespace: true, message: '请输入用户名或邮箱' }]}>
          <Input prefix={<UserOutlined />} size="large" autoComplete="username" maxLength={160} />
        </Form.Item>
        {mode === 'register' && <>
          <Form.Item label="邮箱" name="email"
            rules={[{ required: true, type: 'email', message: '请输入有效邮箱' }]}>
            <Input size="large" autoComplete="email" maxLength={160} />
          </Form.Item>
          <Form.Item label="昵称（可选）" name="display_name">
            <Input size="large" maxLength={100} />
          </Form.Item>
        </>}
        <Form.Item label="密码" name="password"
          rules={[{ required: true, min: mode === 'register' ? 8 : 1, max: 128,
            message: mode === 'register' ? '密码需要8至128位' : '请输入密码' }]}>
          <Input.Password prefix={<LockOutlined />} size="large" maxLength={128}
            autoComplete={mode === 'register' ? 'new-password' : 'current-password'} />
        </Form.Item>
        {mode === 'register' && <Form.Item label="确认密码" name="confirm_password"
          dependencies={['password']} rules={[
            { required: true, message: '请再次输入密码' },
            ({ getFieldValue }) => ({
              validator(_, value) {
                return value === getFieldValue('password')
                  ? Promise.resolve() : Promise.reject(new Error('两次密码不一致'));
              },
            }),
          ]}>
          <Input.Password size="large" autoComplete="new-password" maxLength={128} />
        </Form.Item>}
        <Button type="primary" htmlType="submit" block size="large" loading={submitting}>
          {mode === 'register' ? '注册并登录' : '登录'}
        </Button>
      </Form>
    </Modal>
  );
}
