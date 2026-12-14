import 'package:flutter/material.dart';

import '../domain/entities/product.dart';

class TccProductCard extends StatelessWidget {
  const TccProductCard({
    required this.product,
    required this.onTap,
    this.imageKey,
    this.imageFrameBuilder,
    this.onImageError,
    super.key,
  });

  final Product product;
  final VoidCallback onTap;
  final Key? imageKey;
  final ImageFrameBuilder? imageFrameBuilder;
  final VoidCallback? onImageError;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(8),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Hero(
                tag: 'product-image-${product.id}',
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: Image.network(
                    product.thumbnail,
                    key: imageKey,
                    frameBuilder: imageFrameBuilder,
                    width: 72,
                    height: 72,
                    fit: BoxFit.cover,
                    errorBuilder: (_, _, _) {
                      onImageError?.call();
                      return const SizedBox(
                        width: 72,
                        height: 72,
                        child: ColoredBox(
                          color: Color(0xFFE7EEF0),
                          child: Icon(Icons.image_not_supported_outlined),
                        ),
                      );
                    },
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      product.title,
                      style: textTheme.titleMedium,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 4),
                    Text(product.category, style: textTheme.bodySmall),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 4,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text(
                          '\$${product.price.toStringAsFixed(2)}',
                          style: textTheme.titleSmall,
                        ),
                        Chip(
                          label: Text(
                            '${product.rating.toStringAsFixed(1)} estrelas',
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right),
            ],
          ),
        ),
      ),
    );
  }
}
