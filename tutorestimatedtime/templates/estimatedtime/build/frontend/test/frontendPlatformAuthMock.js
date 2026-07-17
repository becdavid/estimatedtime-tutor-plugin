export const getAuthenticatedHttpClient = jest.fn(() => ({
  get: jest.fn(),
  patch: jest.fn(),
  post: jest.fn(),
}));
