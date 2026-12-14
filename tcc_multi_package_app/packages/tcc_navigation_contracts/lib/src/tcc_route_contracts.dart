class TccRoutes {
  const TccRoutes._();

  static const catalog = 'catalog';
  static const productDetails = 'product-details';
}

class TccPaths {
  const TccPaths._();

  static const catalog = '/';
  static const productDetails = '/products/:id';
}

class TccPathParameters {
  const TccPathParameters._();

  static const productId = 'id';
}
