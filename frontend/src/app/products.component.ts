import { Component, OnDestroy, OnInit } from '@angular/core';
import { NgForm } from '@angular/forms';
import { Router } from '@angular/router';
import { finalize } from 'rxjs/operators';

import { AuthService } from './auth.service';
import { Product, ProductService } from './product.service';

@Component({
  selector: 'app-products',
  templateUrl: './products.component.html',
  styleUrls: ['./products.component.css']
})
export class ProductsComponent implements OnInit, OnDestroy {
  products: Product[] = [];

  nome = '';
  marca = '';
  valor: number | null = null;

  editingId: number | null = null;
  statusMessage = '';
  errorMessage = '';
  isLoading = false;
  isSubmitting = false;
  toastMessage = '';
  toastType: 'success' | 'error' = 'success';

  readonly enqueuedMessage = 'Operação enfileirada.';
  readonly createEnqueuedMessage = 'Operação enfileirada. Atualizando lista automaticamente.';

  private toastTimeoutId: ReturnType<typeof setTimeout> | null = null;
  private autoRefreshTimeoutId: ReturnType<typeof setTimeout> | null = null;
  private readonly brlFormatter = new Intl.NumberFormat('pt-BR', {
    style: 'currency',
    currency: 'BRL'
  });

  constructor(
    private readonly productService: ProductService,
    private readonly authService: AuthService,
    private readonly router: Router
  ) {}

  ngOnInit(): void {
    this.loadProducts();
  }

  ngOnDestroy(): void {
    if (this.toastTimeoutId) {
      clearTimeout(this.toastTimeoutId);
    }
    if (this.autoRefreshTimeoutId) {
      clearTimeout(this.autoRefreshTimeoutId);
    }
  }

  loadProducts(): void {
    this.errorMessage = '';
    this.isLoading = true;
    this.productService
      .getProducts()
      .pipe(
        finalize(() => {
          this.isLoading = false;
        })
      )
      .subscribe({
        next: (products) => {
          this.products = products;
        },
        error: () => {
          this.errorMessage = 'Falha ao carregar produtos';
          this.showToast(this.errorMessage, 'error');
        }
      });
  }

  submit(form: NgForm): void {
    this.errorMessage = '';
    this.statusMessage = '';

    if (form.invalid || this.valor === null) {
      form.control.markAllAsTouched();
      return;
    }

    const payload = {
      nome: this.nome.trim(),
      marca: this.marca.trim(),
      valor: this.valor
    };

    if (!payload.nome || !payload.marca) {
      this.errorMessage = 'Preencha nome e marca.';
      this.showToast(this.errorMessage, 'error');
      return;
    }

    if (this.editingId === null) {
      this.create(payload, form);
      return;
    }

    this.update(this.editingId, payload, form);
  }

  startEdit(product: Product): void {
    this.editingId = product.id;
    this.nome = product.nome;
    this.marca = product.marca;
    this.valor = product.valor;
    this.statusMessage = '';
    this.errorMessage = '';
  }

  cancelEdit(form: NgForm): void {
    form.resetForm();
    this.editingId = null;
    this.nome = '';
    this.marca = '';
    this.valor = null;
  }

  delete(id: number): void {
    const confirmed = window.confirm('Tem certeza que deseja excluir este produto?');
    if (!confirmed) {
      return;
    }

    this.errorMessage = '';
    const previousProducts = [...this.products];
    this.products = this.products.filter((product) => product.id !== id);
    if (this.editingId === id) {
      this.editingId = null;
      this.nome = '';
      this.marca = '';
      this.valor = null;
    }

    this.isSubmitting = true;
    this.productService
      .deleteProduct(id)
      .pipe(
        finalize(() => {
          this.isSubmitting = false;
        })
      )
      .subscribe({
        next: () => {
          this.statusMessage = this.enqueuedMessage;
          this.showToast(this.enqueuedMessage, 'success');
          if (this.editingId === id) {
            this.editingId = null;
            this.nome = '';
            this.marca = '';
            this.valor = null;
          }
        },
        error: () => {
          this.products = previousProducts;
          this.errorMessage = 'Falha ao enviar operação';
          this.showToast(this.errorMessage, 'error');
        }
      });
  }

  logout(): void {
    this.authService.logout();
    this.router.navigate(['/login']);
  }

  formatValor(valor: number): string {
    return this.brlFormatter.format(valor);
  }

  private create(
    payload: { nome: string; marca: string; valor: number },
    form: NgForm
  ): void {
    const previousCount = this.products.length;
    this.isSubmitting = true;
    this.productService
      .createProduct(payload)
      .pipe(
        finalize(() => {
          this.isSubmitting = false;
        })
      )
      .subscribe({
        next: () => {
          this.statusMessage = this.createEnqueuedMessage;
          this.showToast(this.createEnqueuedMessage, 'success');
          this.cancelEdit(form);
          this.refreshAfterCreate(previousCount, 0);
        },
        error: () => {
          this.errorMessage = 'Falha ao enviar operação';
          this.showToast(this.errorMessage, 'error');
        }
      });
  }

  private refreshAfterCreate(previousCount: number, attempt: number): void {
    const maxAttempts = 10;
    if (attempt > maxAttempts) {
      return;
    }

    if (this.autoRefreshTimeoutId) {
      clearTimeout(this.autoRefreshTimeoutId);
    }

    this.autoRefreshTimeoutId = setTimeout(() => {
      this.productService.getProducts().subscribe({
        next: (products) => {
          this.products = products;
          if (products.length <= previousCount) {
            this.refreshAfterCreate(previousCount, attempt + 1);
          }
        },
        error: () => {
          this.refreshAfterCreate(previousCount, attempt + 1);
        }
      });
    }, 1000);
  }

  private update(
    id: number,
    payload: { nome: string; marca: string; valor: number },
    form: NgForm
  ): void {
    this.isSubmitting = true;
    this.errorMessage = '';
    this.productService
      .updateProduct(id, payload)
      .pipe(
        finalize(() => {
          this.isSubmitting = false;
        })
      )
      .subscribe({
        next: () => {
          this.statusMessage = this.enqueuedMessage;
          this.showToast(this.enqueuedMessage, 'success');
          this.cancelEdit(form);
        },
        error: () => {
          this.errorMessage = 'Falha ao enviar operação';
          this.showToast(this.errorMessage, 'error');
        }
      });
  }

  private showToast(message: string, type: 'success' | 'error'): void {
    this.toastMessage = message;
    this.toastType = type;

    if (this.toastTimeoutId) {
      clearTimeout(this.toastTimeoutId);
    }

    this.toastTimeoutId = setTimeout(() => {
      this.toastMessage = '';
    }, 3500);
  }
}
