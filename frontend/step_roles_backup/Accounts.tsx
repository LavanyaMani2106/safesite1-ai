import React, { useCallback, useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import { EmptyState } from '../../components/Common/EmptyState';
import { useAuth } from '../../context/AuthContext';
import * as api from '../../services/api';
import { AccountInfo } from '../../services/api';
import { Trash2 } from 'lucide-react';

export const Accounts: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [accounts, setAccounts] = useState<AccountInfo[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string>('');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setAccounts(await api.getAccounts());
    } catch (err: any) {
      setError(err.response?.data?.error || err.message || 'Failed to load accounts.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isAdmin) void load();
    else setLoading(false);
  }, [isAdmin, load]);

  const handleDelete = async (account: AccountInfo) => {
    if (!window.confirm('Delete the account for ' + account.name + ' (' + account.email + ')? This cannot be undone.')) return;
    setActionError('');
    try {
      await api.deleteAccount(account.id);
      setAccounts((prev) => prev.filter((a) => a.id !== account.id));
    } catch (err: any) {
      setActionError(err.response?.data?.error || err.message || 'Could not delete the account.');
    }
  };

  if (!isAdmin) {
    return (
      <div className="min-h-screen bg-[#0F172A] pb-12">
        <Navbar title="Accounts" subtitle="Who can sign in to SafeSite.AI" />
        <div className="p-8 max-w-7xl mx-auto">
          <EmptyState title="Admins only" description="Only an Admin can see and manage accounts." />
        </div>
      </div>
    );
  }

  const blockedCount = accounts.filter((a) => !a.canSignIn).length;

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Accounts" subtitle="Who can sign in to SafeSite.AI" />

      <div className="p-8 space-y-6 max-w-5xl mx-auto">
        <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800 text-xs text-slate-300 space-y-1">
          <p>
            A worker account can sign in only while it is linked to a worker you registered on the Workers page. Accounts
            that are not linked are blocked until you delete them. The person can then sign up again with their Worker ID
            and a matching face.
          </p>
          <p className="text-slate-500">
            {accounts.length} account(s), {blockedCount} blocked.
          </p>
        </div>

        {error && <ErrorAlert message={error} onRetry={() => void load()} />}
        {actionError && (
          <div role="alert" className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">
            {actionError}
          </div>
        )}

        {loading ? (
          <LoadingSpinner message="Loading accounts..." size="lg" />
        ) : accounts.length === 0 ? (
          <EmptyState title="No accounts" description="Accounts appear here once people sign up." />
        ) : (
          <div className="space-y-3">
            {accounts.map((account) => (
              <div
                key={account.id}
                className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-xl flex items-center gap-4 flex-wrap"
              >
                <div className="w-12 h-12 rounded-full bg-slate-800 border border-slate-700 overflow-hidden flex items-center justify-center shrink-0">
                  {account.photoUrl ? (
                    <img src={account.photoUrl} alt={account.name} className="w-full h-full object-cover" />
                  ) : (
                    <span className="text-sm font-bold text-cyan-400">{account.name.slice(0, 2).toUpperCase()}</span>
                  )}
                </div>
                <div className="flex-1 min-w-[12rem]">
                  <p className="text-sm font-bold text-slate-100">
                    {account.name}
                    {account.id === user?.id && <span className="ml-2 text-[10px] font-semibold text-slate-500">(you)</span>}
                  </p>
                  <p className="text-[11px] text-slate-400">{account.email}</p>
                  <p className="text-[10px] font-mono text-slate-500">{account.id}</p>
                </div>
                <div className="text-[11px] text-slate-400 min-w-[10rem]">
                  <p>
                    Role: <span className="font-semibold text-slate-200">{account.role}</span>
                  </p>
                  <p>
                    Worker:{' '}
                    <span className="font-semibold text-slate-200">
                      {account.workerId ? account.workerId + (account.workerName ? ' (' + account.workerName + ')' : '') : 'none'}
                    </span>
                  </p>
                </div>
                <span
                  title={account.blockedReason || ''}
                  className={`px-2.5 py-1 rounded-full text-[10px] font-extrabold border ${
                    account.canSignIn
                      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                      : 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                  }`}
                >
                  {account.canSignIn ? 'CAN SIGN IN' : 'BLOCKED'}
                </span>
                {account.id !== user?.id && (
                  <button
                    type="button"
                    onClick={() => void handleDelete(account)}
                    aria-label={'Delete ' + account.name}
                    title={'Delete ' + account.name}
                    className="p-2 rounded-lg text-rose-400 hover:text-rose-300 hover:bg-rose-950/40 border border-rose-900/50 transition-colors"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
                {!account.canSignIn && account.blockedReason && (
                  <p className="basis-full text-[11px] text-amber-300">{account.blockedReason}</p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
