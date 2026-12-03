const sessionKey = 'nep.session';
export function session() {
  try {
    return JSON.parse(sessionStorage.getItem(sessionKey));
  } catch {
    return null;
  }
}
export function setSession(value) {
  if (value) sessionStorage.setItem(sessionKey, JSON.stringify(value));
  else sessionStorage.removeItem(sessionKey);
}
const messages = {
  VNPAY_UNCONFIGURED: 'Quán chưa cấu hình VNPAY Sandbox.',
  VNPAY_AMOUNT: 'Số tiền nằm ngoài giới hạn VNPAY (tối thiểu 5.000 ₫).',
  VNPAY_QUERY_UNAVAILABLE:
    'VNPAY chưa trả kết quả tra soát. Hãy chờ và kiểm tra lại sau.',
  VNPAY_INVALID_RESULT:
    'Chưa xác thực được kết quả từ VNPAY. Giao dịch đang chờ đối chiếu.',
  USERNAME_EXISTS: 'Tên đăng nhập đã được sử dụng.',
  MENU_CONFLICT:
    'Dữ liệu thực đơn xung đột. Kiểm tra tên danh mục và các món liên quan.',
  INGREDIENT_EXISTS: 'Tên nguyên liệu đã tồn tại.',
  VALIDATION_ERROR:
    'Dữ liệu chưa hợp lệ. Kiểm tra các trường và giới hạn số lượng.',
  INVALID_CREDENTIALS: 'Tên đăng nhập hoặc mật khẩu chưa đúng.',
  UNAUTHORIZED: 'Vui lòng đăng nhập lại.',
  FORBIDDEN: 'Tài khoản chưa có quyền thực hiện thao tác này.',
  ORDER_NOT_PAYABLE:
    'Đang đồng bộ trạng thái phục vụ. Vui lòng thử lại sau giây lát.',
  MENU_UNAVAILABLE: 'Chưa kết nối được thực đơn. Hãy thử lại.',
  TABLE_RESERVED: 'Bàn này đang được đặt trước.',
  INVALID_ORDER_STATUS: 'Đơn vừa đổi trạng thái. Hãy kiểm tra lại.',
  PRODUCT_UNAVAILABLE: 'Món vừa ngừng bán. Hãy chọn món khác.',
};
async function request(
  path,
  { method = 'GET', body, headers = {} } = {},
  token
) {
  let response;
  try {
    response = await fetch('/api' + path, {
      method,
      cache: 'no-store',
      headers: {
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
        ...headers,
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error(
      'Mất kết nối với quán. Hãy kiểm tra mạng và tải lại dữ liệu.'
    );
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.error || {};
    const error = new Error(
      messages[detail.code] ||
        detail.message ||
        'Yêu cầu thất bại (' + response.status + ').'
    );
    error.status = response.status;
    error.code = detail.code;
    throw error;
  }
  return data;
}
let renewing;
export async function renew() {
  const old = session();
  if (!old) throw new Error('Phiên làm việc đã kết thúc.');
  if (renewing?.key === old.refresh_token) return renewing.promise;
  const key = old.refresh_token;
  const promise = request('/auth/refresh', {
    method: 'POST',
    body: { refresh_token: key },
  })
    .then((value) => {
      if (session()?.refresh_token !== key)
        throw new Error('Phiên làm việc đã thay đổi.');
      setSession({ ...old, ...value });
      return value.access_token;
    })
    .catch((error) => {
      if (
        (error.status === 401 || error.status === 403) &&
        session()?.refresh_token === key
      ) {
        setSession(null);
        window.dispatchEvent(new Event('signed-out'));
      }
      throw error;
    })
    .finally(() => {
      if (renewing?.key === key) renewing = null;
    });
  renewing = { key, promise };
  return promise;
}
export async function api(path, options) {
  const current = session();
  try {
    return await request(path, options, current?.access_token);
  } catch (error) {
    if (
      error.status !== 401 ||
      !current ||
      current.refresh_token !== session()?.refresh_token
    )
      throw error;
    const token =
      current.access_token === session()?.access_token
        ? await renew()
        : session().access_token;
    return request(path, options, token);
  }
}
export async function guestApi(path, options = {}, guestToken) {
  return request(path, {
    ...options,
    headers: {
      ...(options.headers || {}),
      ...(guestToken ? { 'X-Guest-Token': guestToken } : {}),
    },
  });
}
export async function login(username, password) {
  const tokens = await request('/auth/login', {
    method: 'POST',
    body: { username, password },
  });
  const user = await request('/auth/me', {}, tokens.access_token);
  setSession(tokens);
  return user;
}
export const money = (value) =>
  new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(
    value
  );
export const time = (value) =>
  new Date(value).toLocaleTimeString('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
  });
export const shortId = (id) => id.slice(0, 6).toUpperCase();
export const roleNames = {
  admin: 'Quản trị',
  cashier: 'Thu ngân',
  waiter: 'Phục vụ',
  barista: 'Pha chế',
  manager: 'Quản lý',
};
export const states = {
  AWAITING_APPROVAL: 'Chờ phục vụ xác nhận',
  PENDING: 'Đang kiểm tra kho',
  CONFIRMED: 'Chờ pha',
  PREPARING: 'Đang pha',
  READY: 'Chờ phục vụ',
  SERVED: 'Đã phục vụ',
  PAID: 'Đã thanh toán',
  REJECTED: 'Kho từ chối',
  CANCELLED: 'Đã hủy',
  free: 'Bàn trống',
  occupied: 'Có khách',
  reserved: 'Đặt trước',
};
