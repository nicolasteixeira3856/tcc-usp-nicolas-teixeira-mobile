import 'package:flutter/material.dart';

class TccProductCard extends StatelessWidget {
  const TccProductCard({
    required this.id,
    required this.title,
    required this.category,
    required this.price,
    required this.rating,
    required this.thumbnail,
    required this.onTap,
    this.imageKey,
    this.imageFrameBuilder,
    this.onImageError,
    super.key,
  });

  final int id;
  final String title;
  final String category;
  final double price;
  final double rating;
  final String thumbnail;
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
                tag: 'product-image-$id',
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: Image.network(
                    thumbnail,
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
                      title,
                      style: textTheme.titleMedium,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 4),
                    Text(category, style: textTheme.bodySmall),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 4,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text(
                          '\$${price.toStringAsFixed(2)}',
                          style: textTheme.titleSmall,
                        ),
                        Chip(
                          label: Text('${rating.toStringAsFixed(1)} estrelas'),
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
