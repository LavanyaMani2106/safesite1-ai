import React, { useCallback, useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import { EmptyState } from '../../components/Common/EmptyState';
import { useAuth } from '../../context/AuthContext';
import * as api from '../../services/api';
import { AccountInfo } from '../../services/api';
import { Trash2, UserPlus } from 'lucide-react';

const fieldClass =
  'px-3.5 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500';
const errorText = (err: any, fallback: string) => err.response?.data?.error || err.message || fallback;

const labelChip = (label: string) => {
  if (label === 'ADMIN HEAD') return 'bg-amber-500/20 text-amber-300 border-amber-500/40';
  if (label === 'SITE MANAGER') return 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40';
  return 'bg-slate-700/40 text-slate-300 border-slate-600';
};

/** Admin Head only: create Site Managers, disable or delete accounts, hand over the Admin Head role. */
export const Accounts: React.FC = () => {
  const { user } = useAuth();
  const isHead = !!user?.isHead;

  const [accounts, setAccounts] = useState<AccountInfo[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string>('');
  const [notice, setNotice] = useState<string>('');

  const [showForm, setShowForm] = useState<boolean>(false);
  const [mgName, setMgName] = useState<string>('');
  const [mgEmail, setMgEmail] = useState<string>('');
  const [mgPassword, setMgPassword] = useState<string>('');
  const [busy, setBusy] = useState<boolean>(false);

  const [handoverId, setHandoverId] = useState<string | null>(null);
  const [handoverPassword, setHandoverPassword] = useState<string>('');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setAccounts(await api.getAccounts());
    } catch (err: any) {
      setError(errorText(err, 'Failed to load accounts.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isHead) void load();
    else setLoading(false);
  }, [isHead, load]);

  const handleCreateManager = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionError('');
    setNotice('');
    if (!mgName.trim() || !mgEmail.trim()) {
      setActionError("Enter the manager's name and email.");
      return;
    }
    if (mgPassword.length < 8) {
      setActionError('The starting password must be at least 8 characters.');
      return;
    }
    setBusy(true);
    try {
      await api.createManager({ name: mgName.trim(), email: mgEmail.trim(), password: mgPassword });
      setNotice('Site Manager created. Give them the email and starting password, and ask them to change it under My Profile.');
      setMgName('');
      setMgEmail('');
      setMgPassword('');
      setShowForm(false);
      await load();
    } catch (err: any) {
      setActionError(errorText(err, 'Could not create the manager.'));
    } finally {
      setBusy(false);
    }
  };

  const handleToggleActive = async (account: AccountInfo) => {
    setActionError('');
    setNotice('');
    try {
      await api.setAccountActive(account.id, !account.active);
      await load();
    } catch (err: any) {
      setActionError(errorText(err, 'Could not change the account.'));
    }
  };

  const handleDelete = async (account: AccountInfo) => {
    if (!window.confirm('Delete the account for ' + account.name + ' (' + account.email + ')? This cannot be undone.')) return;
    setActionError('');
    setNotice('');
    try {
      await api.deleteAccount(account.id);
      setAccounts((prev) => prev.filter((a) => a.id !== account.id));
    } catch (err: any) {
      setActionError(errorText(err, 'Could not delete the account.'));
    }
  };

  const handleHandover = async (account: AccountInfo) => {
    if (!handoverPassword) {
      setActionError('Enter your current password to hand over the Admin Head role.');
      return;
    }
    setBusy(true);
    setActionError('');
    try {
      await api.makeHead(account.id, handoverPassword);
      setHandoverId(null);
      setHandoverPassword('');
      setNotice(account.name + ' is now the Admin Head. You are a Site Manager and will lose access to this page.');
      window.setTimeout(() => window.location.assign('/dashboard'), 2500);
    } catch (err: any) {
      setActionError(errorText(err, 'Could not hand over the role.'));
    } finally {
      setBusy(false);
    }
  };

  if (!isHead) {
    return (
      <div className="min-h-screen bg-[#0F172A] pb-12">
        <Navbar title="Accounts" subtitle="Who can sign in to SafeSite.AI" />
        <div className="p-8 max-w-7xl mx-auto">
          <EmptyState title="Admin Head only" description="Only the Admin Head can manage accounts." />
        </div>
      </div>
    );
  }

  const blockedCount = accounts.filter((a) => !a.canSignIn).length;

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Accounts" subtitle="Admin Head, Site Managers and Workers" />

      <div className="p-8 space-y-6 max-w-5xl mx-auto">
        <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800 text-xs text-slate-300 space-y-1">
          <p>
            There is exactly one Admin Head. You create Site Manager accounts here. Workers are registered by managers on
            the Workers page, and they can sign in only while their site access has not ended.
          </p>
          <p className="text-slate-500">
            {accounts.length} account(s), {blockedCount} blocked.
          </p>
        </div>

        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => {
              setShowForm((open) => !open);
              setActionError('');
            }}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center gap-2 shadow-lg shadow-cyan-500/25 transition-all"
          >
            <UserPlus className="w-4 h-4" />
            {showForm ? 'Close' : 'New Site Manager'}
          </button>
        </div>

        {showForm && (
          <form onSubmit={handleCreateManager} className="p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
            <h2 className="text-sm font-bold text-slate-100">Create a Site Manager account</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <input type="text" value={mgName} onChange={(e) => setMgName(e.target.value)} placeholder="Full name" aria-label="Manager name" className={fieldClass} />
              <input type="email" value={mgEmail} onChange={(e) => setMgEmail(e.target.value)} placeholder="Email" aria-label="Manager email" className={fieldClass} />
              <input
                type="password"
                value={mgPassword}
                onChange={(e) => setMgPassword(e.target.value)}
                placeholder="Starting password (8+ characters)"
                aria-label="Starting password"
                autoComplete="new-password"
                className={fieldClass}
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-50 transition-colors"
            >
              {busy ? 'Saving...' : 'Create manager'}
            </button>
          </form>
        )}

        {error && <ErrorAlert message={error} onRetry={() => void load()} />}
        {actionError && (
          <div role="alert" className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">
            {actionError}
          </div>
        )}
        {notice && <div className="p-3.5 rounded-xl bg-emerald-950/40 border border-emerald-800/60 text-emerald-300 text-xs">{notice}</div>}

        {loading ? (
          <LoadingSpinner message="Loading accounts..." size="lg" />
        ) : accounts.length === 0 ? (
          <EmptyState title="No accounts" description="Accounts appear here once people sign up." />
        ) : (
          <div className="space-y-3">
            {accounts.map((account) => {
              const isSelf = account.id === user?.id;
              return (
                <div key={account.id} className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-xl flex items-center gap-4 flex-wrap">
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
                      {isSelf && <span className="ml-2 text-[10px] font-semibold text-slate-500">(you)</span>}
                    </p>
                    <p className="text-[11px] text-slate-400">{account.email}</p>
                    <p className="text-[10px] font-mono text-slate-500">{account.id}</p>
                  </div>
                  <div className="text-[11px] text-slate-400 min-w-[10rem] space-y-0.5">
                    <span className={`inline-block px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border ${labelChip(account.label)}`}>
                      {account.label}
                    </span>
                    {account.role === 'USER' && (
                      <p>
                        Worker: <span className="font-semibold text-slate-200">{account.workerId ? account.workerId + (account.workerName ? ' (' + account.workerName + ')' : '') : 'none'}</span>
                      </p>
                    )}
                    {account.accessUntil && <p>Access until {account.accessUntil.replace('T', ' ')}</p>}
                  </div>
                  <span
                    title={account.blockedReason || ''}
                    className={`px-2.5 py-1 rounded-full text-[10px] font-extrabold border ${
                      account.canSignIn ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' : 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                    }`}
                  >
                    {account.canSignIn ? 'CAN SIGN IN' : 'BLOCKED'}
                  </span>
                  {!isSelf && (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => void handleToggleActive(account)}
                        className="px-3 py-1.5 rounded-lg text-[11px] font-bold border text-slate-200 bg-slate-800 hover:bg-slate-700 border-slate-700 transition-colors"
                      >
                        {account.active ? 'Disable' : 'Enable'}
                      </button>
                      {account.role === 'ADMIN' && account.active && (
                        <button
                          type="button"
                          onClick={() => {
                            setHandoverId(handoverId === account.id ? null : account.id);
                            setHandoverPassword('');
                            setActionError('');
                          }}
                          className="px-3 py-1.5 rounded-lg text-[11px] font-bold border text-amber-300 bg-amber-500/10 hover:bg-amber-500/20 border-amber-500/40 transition-colors"
                        >
                          Make Admin Head
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => void handleDelete(account)}
                        aria-label={'Delete ' + account.name}
                        title={'Delete ' + account.name}
                        className="p-2 rounded-lg text-rose-400 hover:text-rose-300 hover:bg-rose-950/40 border border-rose-900/50 transition-colors"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  )}
                  {!account.canSignIn && account.blockedReason && <p className="basis-full text-[11px] text-amber-300">{account.blockedReason}</p>}
                  {handoverId === account.id && (
                    <div className="basis-full p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 space-y-2">
                      <p className="text-xs text-amber-200">
                        {account.name} will become the one Admin Head and you will become a Site Manager. Enter your password to confirm.
                      </p>
                      <div className="flex items-center gap-2 flex-wrap">
                        <input
                          type="password"
                          value={handoverPassword}
                          onChange={(e) => setHandoverPassword(e.target.value)}
                          placeholder="Your current password"
                          aria-label="Your current password"
                          autoComplete="current-password"
                          className={fieldClass}
                        />
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleHandover(account)}
                          className="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-50 transition-colors"
                        >
                          {busy ? 'Handing over...' : 'Confirm handover'}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
