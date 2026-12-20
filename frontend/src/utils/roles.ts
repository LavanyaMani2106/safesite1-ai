import { User } from '../types';

/** Admin Head and Site Managers (both have the ADMIN role on the server). */
export const isManager = (user: User | null | undefined): boolean => user?.role === 'ADMIN';

/** The one Admin Head. */
export const isHead = (user: User | null | undefined): boolean => !!user?.isHead;

/** The name shown for a person's role. */
export const roleLabel = (user: User): string => {
  if (user.role === 'ADMIN') return user.isHead ? 'ADMIN HEAD' : 'SITE MANAGER';
  return 'WORKER';
};
